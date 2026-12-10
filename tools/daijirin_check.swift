// Checks words against the Sanseido Super Daijirin dictionary that ships with macOS.
// Usage: daijirin_check WORD...   or   daijirin_check < words.txt  (one per line)
//        daijirin_check --senses WORD...
// Output (TSV): OK|PART <word> <longest headword match from the start>
// --senses output: <count> <word>
// Prints yes/no data or a sense count only, never definition text: Daijirin's text is copyrighted.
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
var args = Array(CommandLine.arguments.dropFirst())
let senseMode = args.first == "--senses"
if senseMode { args.removeFirst() }
var words = args
if words.isEmpty { while let l = readLine() { if !l.isEmpty { words.append(l) } } }

// Circled sense numbers (①–⑳) are counted in memory. The definition string is never printed.
func senseCount(_ word: String) -> Int {
  let n = (word as NSString).length
  guard n > 0, let raw = DCSCopyTextDefinition(dict, word as CFString, CFRangeMake(0, n)) else {
    return 0
  }
  let text = raw.takeRetainedValue() as String
  var digits = Set<UInt32>()
  var enclosedKana = Set<UInt32>()
  for scalar in text.unicodeScalars {
    let value = scalar.value
    if value >= 0x2460 && value <= 0x2473 { digits.insert(value) }
    if value >= 0x32D0 && value <= 0x32FE { enclosedKana.insert(value) }
  }
  if !digits.isEmpty { return digits.count }
  if !enclosedKana.isEmpty { return enclosedKana.count }
  return text.isEmpty ? 0 : 1
}

for w in words {
  if senseMode {
    print("\(senseCount(w))\t\(w)")
    continue
  }
  let n = (w as NSString).length
  let r = DCSGetTermRangeInString(dict, w as CFString, 0)
  let found = r.location != kCFNotFound
  let match = found ? (w as NSString).substring(with: NSRange(location: r.location, length: r.length)) : ""
  let whole = found && r.location == 0 && r.length == n
    && DCSCopyTextDefinition(dict, w as CFString, CFRangeMake(0, n)) != nil
  print("\(whole ? "OK" : "PART")\t\(w)\t\(match)")
}
