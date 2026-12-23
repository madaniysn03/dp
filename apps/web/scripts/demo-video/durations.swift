import AVFoundation
let sem = DispatchSemaphore(value: 0)
Task {
  var out: [String: Double] = [:]
  let dir = URL(fileURLWithPath: CommandLine.arguments[1])
  for f in try FileManager.default.contentsOfDirectory(atPath: dir.path) where f.hasSuffix(".mp3") {
    out[String(f.dropLast(4))] = try await AVURLAsset(url: dir.appendingPathComponent(f)).load(.duration).seconds
  }
  print(String(data: try JSONSerialization.data(withJSONObject: out, options: [.sortedKeys, .prettyPrinted]), encoding: .utf8)!)
  sem.signal()
}
sem.wait()
