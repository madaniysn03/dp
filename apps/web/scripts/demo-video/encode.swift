// Encode les images capturées (out/frames + frames.json) en MP4 H.264 30 i/s, avec AVFoundation (macOS, aucun outil externe).
// Usage : swift encode.swift <dossier out> <fichier.mp4>
import AVFoundation
import AppKit

struct Frame: Decodable { let file: String; let t: Double }
struct Capture: Decodable { let duration: Double; let frames: [Frame] }

let args = CommandLine.arguments
let outDir = URL(fileURLWithPath: args[1]), dest = URL(fileURLWithPath: args[2])
let cap = try JSONDecoder().decode(Capture.self, from: Data(contentsOf: outDir.appendingPathComponent("frames.json")))
let fps: Int32 = 30, W = 1280, H = 720
try? FileManager.default.removeItem(at: dest)
let writer = try AVAssetWriter(outputURL: dest, fileType: .mp4)
let input = AVAssetWriterInput(mediaType: .video, outputSettings: [
  AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: W, AVVideoHeightKey: H,
  AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: 2_500_000, AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel],
])
input.expectsMediaDataInRealTime = false
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: input, sourcePixelBufferAttributes: [
  kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32ARGB, kCVPixelBufferWidthKey as String: W, kCVPixelBufferHeightKey as String: H,
])
writer.add(input)
writer.startWriting()
writer.startSession(atSourceTime: .zero)

func buffer(_ path: URL) -> CVPixelBuffer? {
  guard let img = NSImage(contentsOf: path), let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { return nil }
  var pb: CVPixelBuffer?
  CVPixelBufferPoolCreatePixelBuffer(nil, adaptor.pixelBufferPool!, &pb)
  guard let b = pb else { return nil }
  CVPixelBufferLockBaseAddress(b, [])
  let ctx = CGContext(data: CVPixelBufferGetBaseAddress(b), width: W, height: H, bitsPerComponent: 8,
                      bytesPerRow: CVPixelBufferGetBytesPerRow(b), space: CGColorSpaceCreateDeviceRGB(),
                      bitmapInfo: CGImageAlphaInfo.noneSkipFirst.rawValue)!
  ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1)); ctx.fill(CGRect(x: 0, y: 0, width: W, height: H))
  ctx.draw(cg, in: CGRect(x: 0, y: 0, width: W, height: H))
  CVPixelBufferUnlockBaseAddress(b, [])
  return b
}

let total = Int((cap.duration * Double(fps)).rounded(.up))
var idx = 0
var current: CVPixelBuffer? = nil
for i in 0..<total {
  let t = Double(i) / Double(fps)
  var changed = false
  while idx < cap.frames.count && cap.frames[idx].t <= t { idx += 1; changed = true }
  if changed || current == nil, idx > 0 { current = buffer(outDir.appendingPathComponent("frames").appendingPathComponent(cap.frames[idx - 1].file)) ?? current }
  guard let b = current else { continue }
  while !input.isReadyForMoreMediaData { Thread.sleep(forTimeInterval: 0.002) }
  adaptor.append(b, withPresentationTime: CMTime(value: CMTimeValue(i), timescale: fps))
}
input.markAsFinished()
let done = DispatchSemaphore(value: 0)
writer.finishWriting { done.signal() }
done.wait()
print(writer.status == .completed ? "OK \(dest.path) \(total) images" : "ÉCHEC \(String(describing: writer.error))")
