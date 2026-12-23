import AppKit
import ImageIO
import UniformTypeIdentifiers

// Системная картинка остаётся на диске после завершения анимации и между входами.
enum DesktopWallpaper {
    static func install(screen: NSScreen, scene: MotionFrame, title: String, lowMemory: Bool) throws {
        guard let number = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber,
              let displayUUID = CGDisplayCreateUUIDFromDisplayID(number.uint32Value)?.takeRetainedValue()
        else { throw RenderError("Экран недоступен") }
        let id = CFUUIDCreateString(nil, displayUUID)! as String
        let frame = screen.frame, safe = screen.visibleFrame
        let maxSide: CGFloat = lowMemory ? 720 : 1920
        let scale = min(screen.backingScaleFactor, maxSide / max(1, max(frame.width, frame.height)))
        let width = max(1, Int((frame.width * scale).rounded())), height = max(1, Int((frame.height * scale).rounded()))
        let folder = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/BOGOM/CORE-v2/desktop")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let edition = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "4"
        let image = folder.appendingPathComponent("BOGOM-\(edition)-\(id)-\(width)x\(height).png")
        if !FileManager.default.fileExists(atPath: image.path) {
            guard let colors = CGColorSpace(name: CGColorSpace.sRGB),
                  let bitmap = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
                                         bytesPerRow: width*4, space: colors, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
            else { throw RenderError("Не удалось подготовить фон") }
            bitmap.scaleBy(x: scale, y: scale)
            bitmap.setFillColor(red: 0.015, green: 0.019, blue: 0.040, alpha: 1)
            bitmap.fill(CGRect(origin: .zero, size: frame.size))
            let side = min(frame.height * 0.67, frame.width * 0.86)
            guard let dust = FlatPresenceView.raster(scene.geometry ?? .resting, points: 1200) else {
                throw RenderError("Не удалось подготовить силуэт")
            }
            bitmap.draw(dust, in: CGRect(x: (frame.width-side)/2, y: frame.height * 0.5865 - side/2, width: side, height: side))
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(cgContext: bitmap, flipped: false)
            let label = NSAttributedString(string: title, attributes: [.font: NSFont.systemFont(ofSize: 11, weight: .semibold),
                .kern: 1.15, .foregroundColor: NSColor(srgbRed: 0.77, green: 0.82, blue: 0.89, alpha: 0.76)])
            label.draw(at: CGPoint(x: safe.minX - frame.minX + 24, y: safe.minY - frame.minY + 18))
            NSGraphicsContext.restoreGraphicsState()
            let data = NSMutableData()
            guard let rendered = bitmap.makeImage(),
                  let destination = CGImageDestinationCreateWithData(data, UTType.png.identifier as CFString, 1, nil)
            else { throw RenderError("Не удалось сохранить фон") }
            CGImageDestinationAddImage(destination, rendered, nil)
            guard CGImageDestinationFinalize(destination) else { throw RenderError("Не удалось записать картинку фона") }
            try (data as Data).write(to: image, options: .atomic)
        }
        let workspace = NSWorkspace.shared
        if workspace.desktopImageURL(for: screen)?.standardizedFileURL != image.standardizedFileURL {
            try workspace.setDesktopImageURL(image, for: screen, options: [.allowClipping: false,
                .imageScaling: NSImageScaling.scaleProportionallyUpOrDown.rawValue])
        }
    }
}
