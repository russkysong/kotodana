// Checks words against the Sanseido Super Daijirin dictionary that ships with macOS.
// Usage: daijirin_check WORD...   or   daijirin_check < words.txt  (one per line)
// Output (TSV): OK|PART <word> <longest headword match from the start>
// Prints yes/no data only, never definition text: Daijirin's text is copyrighted.
import Foundation
import CoreServices

func findDaijirin() -> URL? {
  let roots = ["/System/Library/AssetsV2", "/System/Library/Assets", "/Library/Dictionaries"]
  for root in roots {
    guard let e = FileManager.default.enumerator(atPath: root) else { continue }
    while let p = e.nextObject() as? String {
      if p.hasSuffix("Super Daijirin.dictionary") { return URL(fileURLWithPath: root + "/" + p) }
    }
  }
  return nil
}
typealias CreateFn = @convention(c) (CFURL) -> Unmanaged<AnyObject>?
guard let url = findDaijirin(),
      let sym = dlsym(dlopen(nil, RTLD_NOW), "DCSDictionaryCreate"),
      let ref = unsafeBitCast(sym, to: CreateFn.self)(url as CFURL) else {
  FileHandle.standardError.write("Super Daijirin not found on this Mac\n".data(using: .utf8)!); exit(2)
}
let dict = ref.takeRetainedValue() as! DCSDictionary
var words = Array(CommandLine.arguments.dropFirst())
if words.isEmpty { while let l = readLine() { if !l.isEmpty { words.append(l) } } }
for w in words {
  let n = (w as NSString).length
  let r = DCSGetTermRangeInString(dict, w as CFString, 0)
  let found = r.location != kCFNotFound
  let match = found ? (w as NSString).substring(with: NSRange(location: r.location, length: r.length)) : ""
  let whole = found && r.location == 0 && r.length == n
    && DCSCopyTextDefinition(dict, w as CFString, CFRangeMake(0, n)) != nil
  print("\(whole ? "OK" : "PART")\t\(w)\t\(match)")
}
