import AVFoundation
import AppKit
import Foundation
import ImageIO
import Photos

func verify(_ base: String) {
  let urls = [".JPG", ".MOV"].map { URL(fileURLWithPath: base + $0) }
  let src = CGImageSourceCreateWithURL(urls[0] as CFURL, nil)!
  let props = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as! [String: Any]
  let id = (props[kCGImagePropertyMakerAppleDictionary as String] as! NSDictionary)["17"] as! String
  let asset = AVURLAsset(url: urls[1])
  let ids = asset.metadata(forFormat: .quickTimeMetadata).filter {
    $0.identifier == .quickTimeMetadataContentIdentifier
  }.map { $0.stringValue! }
  precondition(ids == [id])
  let track = asset.tracks(withMediaType: .video).first!
  let meta = asset.tracks(withMediaType: .metadata).first!
  let reader = try! AVAssetReader(asset: asset)
  let output = AVAssetReaderTrackOutput(track: meta, outputSettings: nil)
  let adaptor = AVAssetReaderOutputMetadataAdaptor(assetReaderTrackOutput: output)
  reader.add(output)
  reader.startReading()
  guard let group = adaptor.nextTimedMetadataGroup(),
    group.timeRange.start.seconds == 1.5,
    group.items.first?.identifier?.rawValue == "mdta/com.apple.quicktime.still-image-time",
    track.naturalSize == CGSize(width: 1080, height: 1440), asset.duration.seconds == 3,
    track.nominalFrameRate == 30
  else { exit(1) }
  print("verified", URL(fileURLWithPath: base).lastPathComponent)
  var done = false
  PHLivePhoto.request(
    withResourceFileURLs: urls, placeholderImage: nil,
    targetSize: CGSize(width: 1080, height: 1440), contentMode: .aspectFit
  ) { live, info in
    if info[PHLivePhotoInfoIsDegradedKey] as? Bool == true { return }
    guard let l = live else {
      print("invalid", info)
      exit(1)
    }
    let types = PHAssetResource.assetResources(for: l).map { $0.type.rawValue }.sorted()
    precondition(types == [1, 9])
    print("PHLivePhoto verified", types)
    done = true
  }
  let deadline = Date().addingTimeInterval(12)
  while !done && Date() < deadline { RunLoop.main.run(until: Date().addingTimeInterval(0.03)) }
  if !done { exit(2) }
}
for base in CommandLine.arguments.dropFirst() { verify(base) }
