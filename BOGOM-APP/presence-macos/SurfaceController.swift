import AppKit
import MetalKit

final class SpaceView: MTKView {
    weak var scene: PresenceRenderer?
    var edgeLimit = 720
    override var acceptsFirstResponder: Bool { true }
    override func mouseDown(with event: NSEvent) {
        if event.clickCount == 2 { scene?.yaw = -0.07; scene?.pitch = 0.07; scene?.zoom = 0.94 }
    }
    override func mouseDragged(with event: NSEvent) {
        scene?.yaw += Float(event.deltaX) * 0.012
        if let scene { scene.pitch = min(1.3, max(-1.3, scene.pitch + Float(event.deltaY) * 0.010)) }
    }
    override func scrollWheel(with event: NSEvent) {
        if let scene { scene.zoom = min(1.7, max(0.55, scene.zoom + Float(event.scrollingDeltaY) * 0.009)) }
    }
    func resizeDrawable() {
        let size = bounds.size
        let scale = min(window?.backingScaleFactor ?? 1, CGFloat(edgeLimit) / max(1, max(size.width, size.height)))
        drawableSize = CGSize(width: max(1, (size.width * scale).rounded()),
                              height: max(1, (size.height * scale).rounded()))
    }
    override func setFrameSize(_ newSize: NSSize) { super.setFrameSize(newSize); resizeDrawable() }
    override func viewDidChangeBackingProperties() { super.viewDidChangeBackingProperties(); resizeDrawable() }
}

// Управляет только ресурсами рисунка. Данные SOUL и выбор образа остаются у CORE.
final class SurfaceController {
    private weak var content: NSView?
    private let shader: URL
    private let preparation = OperationQueue()
    private let desktopClock: Bool
    private var pulse: Timer?, pulseFPS = 0
    private var revision = 0
    private var build: BlockOperation?
    private var expiry = 0.0
    private var desired = ParticlePlan.off
    private var scene: MotionFrame
    private var camera: (Float, Float, Float) = (-0.07, 0.07, 0.94)
    private(set) var renderer: PresenceRenderer?
    private(set) var view: SpaceView?
    var onFailure: ((RenderLevel) -> Void)?
    var onChange: (() -> Void)?
    var level: RenderLevel { renderer?.level ?? .off }
    var permitted: Bool {
        ProcessInfo.processInfo.systemUptime < expiry && desired.level != .off
            && (content?.window?.occlusionState.contains(.visible) == true)
            && content?.window?.screen != nil
    }

    init(content: NSView, shader: URL, scene: MotionFrame, desktopClock: Bool = false) {
        self.content = content; self.shader = shader; self.scene = scene
        self.desktopClock = desktopClock
        preparation.maxConcurrentOperationCount = 1
        preparation.qualityOfService = .utility
    }

    func accept(_ frame: MotionFrame, forget: Bool) {
        scene = frame
        renderer?.accept(frame, forget: forget)
    }

    func stop() {
        expiry = 0
        pulse?.invalidate(); pulse = nil; pulseFPS = 0
        guard desired != .off || build != nil || renderer != nil else { return }
        revision += 1; desired = .off
        build?.cancel(); build = nil
        if let renderer { camera = (renderer.yaw, renderer.pitch, renderer.zoom) }
        view?.isPaused = true
        view?.delegate = nil
        view?.removeFromSuperview()
        view?.releaseDrawables()
        renderer?.use(.off, cloud: nil)
        view = nil; renderer = nil
        onChange?()
    }

    func expireIfNeeded() {
        if desired != .off && !permitted { stop() }
    }

    func allow(_ next: ParticlePlan, device: MTLDevice?, until: Double) {
        guard next.supported, next.level != .off, let device, until > ProcessInfo.processInfo.systemUptime,
              content?.window?.screen != nil, content?.window?.occlusionState.contains(.visible) == true
        else { stop(); return }
        expiry = until
        let sameBuffer = next.capacity == desired.capacity
        desired = next
        if sameBuffer {
            if build != nil { return }
            if let renderer, let cloud = renderer.cloud, renderer.plan.capacity == next.capacity {
                renderer.use(next, cloud: cloud)
                if view?.edgeLimit != next.edge { view?.edgeLimit = next.edge; view?.resizeDrawable() }
                if view?.preferredFramesPerSecond != next.fps { view?.preferredFramesPerSecond = next.fps }
                if let view { schedule(view, fps: next.fps) }
                return
            }
        }
        revision += 1
        build?.cancel()
        if level.rawValue > next.level.rawValue {
            view?.isPaused = true
            view?.isHidden = true
            view?.releaseDrawables()
            renderer?.use(.off, cloud: nil)
        }
        let version = revision, hardware = renderer?.hardware, url = shader
        let operation = BlockOperation()
        build = operation
        operation.addExecutionBlock { [weak self, weak operation] in
            guard operation?.isCancelled == false else { return }
            do {
                let backend = try hardware ?? DustHardware(device: device, shader: url)
                guard operation?.isCancelled == false else { return }
                let buffer = try backend.cloud(for: next)
                DispatchQueue.main.async { [weak self] in
                    guard let self, self.revision == version else { return }
                    self.build = nil
                    guard self.permitted else { self.stop(); return }
                    self.show(backend, buffer: buffer, plan: self.desired)
                }
            } catch {
                DispatchQueue.main.async { [weak self] in
                    guard let self, self.revision == version else { return }
                    self.stop(); self.onFailure?(next.level)
                }
            }
        }
        preparation.addOperation(operation)
    }

    private func show(_ hardware: DustHardware, buffer: MTLBuffer, plan: ParticlePlan) {
        guard let content else { stop(); return }
        let engine = renderer ?? PresenceRenderer(hardware: hardware)
        if renderer == nil {
            (engine.yaw, engine.pitch, engine.zoom) = camera
            engine.accept(scene, forget: true)
            engine.canDraw = { [weak self] in self?.permitted == true }
            engine.onFailure = { [weak self] in
                guard let self else { return }
                let failed = self.level
                self.stop(); self.onFailure?(failed)
            }
        }
        engine.reduceMotion = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        engine.use(plan, cloud: buffer)
        renderer = engine
        let surface = view ?? SpaceView(frame: content.bounds, device: hardware.device)
        surface.isPaused = true
        surface.autoResizeDrawable = false
        surface.colorPixelFormat = .bgra8Unorm
        surface.edgeLimit = plan.edge
        surface.preferredFramesPerSecond = plan.fps
        if view == nil {
            surface.autoresizingMask = [.width, .height]
            content.addSubview(surface, positioned: .below, relativeTo: content.subviews.first)
            view = surface
        }
        surface.scene = engine; surface.delegate = engine
        surface.resizeDrawable()
        surface.isHidden = false
        schedule(surface, fps: plan.fps)
        onChange?()
    }

    private func schedule(_ surface: SpaceView, fps: Int) {
        guard desktopClock else { surface.isPaused = false; return }
        // У фонового окна macOS может не запросить очередной кадр. Пока рабочий стол
        // виден, рисуем с частотой, разрешённой CORE. Невидимый выход освобождается.
        surface.isPaused = true
        guard pulse == nil || fps != pulseFPS else { return }
        pulse?.invalidate(); pulseFPS = fps
        let timer = Timer(timeInterval: 1 / Double(fps), repeats: true) { [weak self, weak surface] _ in
            guard let self, let surface else { return }
            if self.permitted && !surface.isHidden { surface.draw() }
            else if !self.permitted { self.stop() }
        }
        timer.tolerance = 0.05 / Double(fps)
        RunLoop.main.add(timer, forMode: .common); pulse = timer
    }
}
