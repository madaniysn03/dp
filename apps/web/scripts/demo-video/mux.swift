// Ajoute la voix off au MP4 : chaque phrase (voice/<id>.mp3) est placée à son instant (out/captions.json).
// Usage : swift mux.swift <video.mp4> <out> <voice> <sortie.mp4>
import AVFoundation

struct Cap: Decodable { let id: String; let start: Double }
let a = CommandLine.arguments
let videoURL = URL(fileURLWithPath: a[1]), outDir = URL(fileURLWithPath: a[2]), voiceDir = URL(fileURLWithPath: a[3]), dest = URL(fileURLWithPath: a[4])
let caps = try JSONDecoder().decode([Cap].self, from: Data(contentsOf: outDir.appendingPathComponent("captions.json")))

let sem = DispatchSemaphore(value: 0)
Task {
  do {
    let comp = AVMutableComposition()
    let video = AVURLAsset(url: videoURL)
    let vDuration = try await video.load(.duration)
    let vTrack = try await video.loadTracks(withMediaType: .video)[0]
    let cv = comp.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid)!
    try cv.insertTimeRange(CMTimeRange(start: .zero, duration: vDuration), of: vTrack, at: .zero)
    let ca = comp.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid)!
    for c in caps {
      let clip = AVURLAsset(url: voiceDir.appendingPathComponent("\(c.id).m4a"))
      let d = try await clip.load(.duration)
      let at = CMTime(seconds: c.start + 0.15, preferredTimescale: 600)
      let room = CMTimeSubtract(vDuration, at)
      try ca.insertTimeRange(CMTimeRange(start: .zero, duration: CMTimeMinimum(d, room)), of: try await clip.loadTracks(withMediaType: .audio)[0], at: at)
    }
    try? FileManager.default.removeItem(at: dest)
    guard let exp = AVAssetExportSession(asset: comp, presetName: AVAssetExportPresetPassthrough) else { throw NSError(domain: "mux", code: 1) }
    try await exp.export(to: dest, as: .mp4)
    print("OK \(dest.path)")
  } catch { print("ÉCHEC \(error)") }
  sem.signal()
}
sem.wait()
