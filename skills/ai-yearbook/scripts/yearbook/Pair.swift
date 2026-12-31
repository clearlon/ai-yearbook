import AVFoundation
import Foundation
import ImageIO

let args = CommandLine.arguments
func url(_ p: String) -> URL { URL(fileURLWithPath: p) }
let uid = UUID().uuidString
let origin = CGImageSourceCreateWithURL(url(args[1]) as CFURL, nil)!
let image = CGImageSourceCreateImageAtIndex(origin, 0, nil)!
let target = CGImageDestinationCreateWithURL(
  url(args[3] + ".JPG") as CFURL, "public.jpeg" as CFString, 1, nil)!
let props: [CFString: Any] = [
  kCGImagePropertyMakerAppleDictionary: ["17": uid],
  kCGImageDestinationLossyCompressionQuality: 0.99, kCGImagePropertyOrientation: 1,
]
CGImageDestinationAddImage(target, image, props as CFDictionary)
precondition(CGImageDestinationFinalize(target))
let src = AVURLAsset(url: url(args[2]))
let track = src.tracks(withMediaType: .video)[0]
let rd = try AVAssetReader(asset: src)
let videoOut = AVAssetReaderTrackOutput(track: track, outputSettings: nil)
videoOut.alwaysCopiesSampleData = false
rd.add(videoOut)
let wr = try AVAssetWriter(outputURL: url(args[3] + ".MOV"), fileType: .mov)
let video = AVAssetWriterInput(
  mediaType: .video, outputSettings: nil,
  sourceFormatHint: track.formatDescriptions[0] as! CMFormatDescription)
video.transform = track.preferredTransform
wr.add(video)
let id = AVMutableMetadataItem()
id.identifier = .quickTimeMetadataContentIdentifier
id.value = uid as NSString
id.dataType = kCMMetadataBaseDataType_UTF8 as String
wr.metadata = [id]
let key = "com.apple.quicktime.still-image-time"
let spec: [String: Any] = [
  kCMMetadataFormatDescriptionMetadataSpecificationKey_Identifier as String: "mdta/" + key,
  kCMMetadataFormatDescriptionMetadataSpecificationKey_DataType as String:
    kCMMetadataBaseDataType_SInt8,
]
var hint: CMMetadataFormatDescription?
let status = CMMetadataFormatDescriptionCreateWithMetadataSpecifications(
  allocator: kCFAllocatorDefault, metadataType: kCMMetadataFormatType_Boxed,
  metadataSpecifications: [spec] as CFArray, formatDescriptionOut: &hint)
precondition(status == 0)
let meta = AVAssetWriterInput(mediaType: .metadata, outputSettings: nil, sourceFormatHint: hint)
let adapter = AVAssetWriterInputMetadataAdaptor(assetWriterInput: meta)
wr.add(meta)
guard wr.startWriting(), rd.startReading() else { fatalError("start") }
wr.startSession(atSourceTime: .zero)
let marker = AVMutableMetadataItem()
marker.key = key as NSString
marker.keySpace = .quickTimeMetadata
marker.dataType = kCMMetadataBaseDataType_SInt8 as String
marker.value = NSNumber(value: Int8(0))
let stamp = CMTimeRange(
  start: CMTime(value: 45, timescale: 30), duration: CMTime(value: 1, timescale: 30))
precondition(adapter.append(AVTimedMetadataGroup(items: [marker], timeRange: stamp)))
meta.markAsFinished()
var frames = 0
while let sample = videoOut.copyNextSampleBuffer() {
  while !video.isReadyForMoreMediaData {
    if wr.status == .failed { fatalError("failed") }
    Thread.sleep(forTimeInterval: 0.002)
  }
  precondition(video.append(sample))
  frames += CMSampleBufferGetNumSamples(sample)
}
precondition(frames == 90 && rd.status == .completed)
video.markAsFinished()
wr.endSession(atSourceTime: CMTime(value: 3, timescale: 1))
let sem = DispatchSemaphore(value: 0)
wr.finishWriting { sem.signal() }
sem.wait()
precondition(wr.status == .completed)
