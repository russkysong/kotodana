// Translates dictionary glosses into Korean with the on-device translator.
// Input JSONL: {"id","lang":"ja"|"en","text"}
// Output JSONL: {"id","ko"}
// One process, batched, so a glossary build does not start a session per word.
import Foundation
import Translation

struct Job: Codable {
  let id: String
  let lang: String
  let text: String
}

struct Done: Codable {
  let id: String
  let ko: String
}

@main
struct TranslateGloss {
  static func main() async {
    let decoder = JSONDecoder()
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.withoutEscapingSlashes]
    var jobs: [Job] = []
    while let line = readLine() {
      let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)
      if trimmed.isEmpty { continue }
      guard let job = try? decoder.decode(Job.self, from: Data(trimmed.utf8)) else {
        fputs("bad job\n", stderr)
        exit(1)
      }
      jobs.append(job)
    }
    let sessions: [String: TranslationSession] = [
      "ja": TranslationSession(
        installedSource: Locale.Language(identifier: "ja"),
        target: Locale.Language(identifier: "ko"),
        preferredStrategy: .highFidelity
      ),
      "en": TranslationSession(
        installedSource: Locale.Language(identifier: "en"),
        target: Locale.Language(identifier: "ko"),
        preferredStrategy: .highFidelity
      ),
    ]
    for session in sessions.values {
      do { try await session.prepareTranslation() } catch {
        fputs("prepare failed: \(error)\n", stderr)
        exit(1)
      }
    }
    let batchSize = 24
    for lang in ["ja", "en"] {
      let group = jobs.filter { $0.lang == lang }
      guard !group.isEmpty, let session = sessions[lang] else { continue }
      var index = 0
      while index < group.count {
        let end = min(index + batchSize, group.count)
        let slice = group[index..<end]
        let requests = slice.map {
          TranslationSession.Request(sourceText: $0.text, clientIdentifier: $0.id)
        }
        do {
          let responses = try await session.translations(from: requests)
          for response in responses {
            let done = Done(id: response.clientIdentifier ?? "", ko: response.targetText)
            if let data = try? encoder.encode(done), let line = String(data: data, encoding: .utf8) {
              print(line)
              fflush(stdout)
            }
          }
        } catch {
          for job in slice {
            do {
              let response = try await session.translate(job.text)
              let done = Done(id: job.id, ko: response.targetText)
              if let data = try? encoder.encode(done), let line = String(data: data, encoding: .utf8) {
                print(line)
                fflush(stdout)
              }
            } catch {
              fputs("skip \(job.id)\n", stderr)
            }
          }
        }
        index = end
      }
    }
  }
}
