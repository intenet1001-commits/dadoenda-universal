// Read the text on a screenshot with macOS Vision (Korean + English) and print one JSON line per
// text box: {"t": text, "x": left, "y": top, "w": width, "h": height} in image pixels, plus "ws" (per-word
// [text, x, y, w, h]) when the line has spaces.
//   phone-ocr <path>     one image, then exit (exit 2 if the image cannot be read)
//   phone-ocr --serve    one path per stdin line; after each image prints its boxes and a line "##END##"
//                        (an unreadable image prints "##ERR##" before the end line). Vision stays loaded.
import Foundation
import Vision
import AppKit

let END = "##END##"

func boxes(_ path: String) -> [String]? {
    guard let image = NSImage(contentsOfFile: path),
          let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else { return nil }
    let W = Double(cg.width), H = Double(cg.height)
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["ko-KR", "en-US"]
    request.usesLanguageCorrection = false
    do { try VNImageRequestHandler(cgImage: cg, options: [:]).perform([request]) } catch { return nil }
    var out: [String] = []
    for obs in request.results ?? [] {
        guard let top = obs.topCandidates(1).first else { continue }
        let b = obs.boundingBox
        var o: [String: Any] = ["t": top.string, "x": Int(b.minX * W), "y": Int((1 - b.maxY) * H), "w": Int(b.width * W), "h": Int(b.height * H)]
        // 띄어쓴 줄은 낱말마다 위치도 준다(붙어 읽힌 탭 줄을 간격으로 나누려고): "ws": [[글자, x, y, w, h], ...]
        let s = top.string
        if s.contains(" ") {
            var ws: [[Any]] = []
            for part in s.split(separator: " ", omittingEmptySubsequences: true) {
                if let r = (try? top.boundingBox(for: part.startIndex..<part.endIndex))??.boundingBox {
                    ws.append([String(part), Int(r.minX * W), Int((1 - r.maxY) * H), Int(r.width * W), Int(r.height * H)])
                }
            }
            if ws.count > 1 { o["ws"] = ws }
        }
        if let data = try? JSONSerialization.data(withJSONObject: o), let s = String(data: data, encoding: .utf8) { out.append(s) }
    }
    return out
}

let args = CommandLine.arguments
if args.count > 1 && args[1] == "--serve" {
    while let line = readLine() {
        let path = line.trimmingCharacters(in: .whitespacesAndNewlines)
        if path.isEmpty { continue }
        autoreleasepool {
            if let lines = boxes(path) {
                for s in lines { print(s) }
            } else {
                print("##ERR##")
            }
        }
        print(END)
        fflush(stdout)
    }
    exit(0)
}
guard args.count > 1, let lines = boxes(args[1]) else { exit(2) }
for s in lines { print(s) }
