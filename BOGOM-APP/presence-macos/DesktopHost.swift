import AppKit
import MetalKit
import os

struct DesktopPlan: Decodable {
    enum Mode: String, Decodable { case off, volume = "3d", flat = "2d", still = "static" }
    let mode: Mode, particles: ParticlePlan
    let points, fps: Int
    let glint: Bool
    var supported: Bool {
        guard particles.supported else { return false }
        switch mode {
        case .volume: return particles.level != .off && points == 0 && fps == 0
        case .flat: return !glint && particles == .off && (1...3200).contains(points) && (1...12).contains(fps)
        case .still: return !glint && particles == .off && (1...3200).contains(points) && fps == 0
        case .off: return !glint && particles == .off && points == 0 && fps == 0
        }
    }
}

private struct DesktopPacket: Decodable {
    let reply: DeskReply?
    let sequence: Int, title: String, scene: MotionFrame, screens: [String: DesktopPlan]
}

private final class BackdropWindow: NSWindow {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class DesktopOutput {
    let window: NSWindow
    let signature = DesktopSignature(frame: .zero)
    let volume: SurfaceController
    let touch: DustPanel
    private let content: NSView
    private(set) var flat: FlatPresenceView?
    private var device: MTLDevice?
    private let log = Logger(subsystem: "ru.bogom.presence.desktop", category: "Rendering")
    private var activity: NSObjectProtocol?, measurements = ""
    private var cap = RenderLevel.full, retryAt = 0.0, expiry = 0.0
    private var wallpaperReady = false, measured = false, lowMemory = false, wallpaperRetryAt = 0.0
    private var screenFrame = NSRect.zero
    private var colorMotion = false
    private(set) var mode: DesktopPlan.Mode = .off
    var visible: Bool { window.isVisible && window.occlusionState.contains(.visible) && window.screen != nil }
    private var permitted: Bool { visible && ProcessInfo.processInfo.systemUptime < expiry }

    init(screen: NSScreen, shader: URL) {
        let w = BackdropWindow(contentRect: screen.frame, styleMask: .borderless, backing: .buffered, defer: false)
        window = w
        touch = DustPanel(screen.frame)
        content = NSView(frame: NSRect(origin: .zero, size: screen.frame.size)); w.contentView = content
        volume = SurfaceController(content: content, shader: shader,
                                   scene: MotionFrame(form: "self", energy: 0.12, pace: 0.76, warmth: 0.47), desktopClock: true)
        w.title = "BOGOM Desktop"; w.isReleasedWhenClosed = false
        w.backgroundColor = .clear; w.isOpaque = false; w.hasShadow = false
        w.ignoresMouseEvents = true; w.hidesOnDeactivate = false; w.isExcludedFromWindowsMenu = true
        w.animationBehavior = .none
        w.level = NSWindow.Level(rawValue: Int(CGWindowLevelForKey(.desktopWindow)) + 1)
        w.collectionBehavior = [.canJoinAllSpaces, .stationary, .ignoresCycle]
        content.addSubview(signature); signature.isHidden = true
        signature.permitted = { [weak self] in self?.permitted == true }
        volume.onFailure = { [weak self] level in
            guard let self else { return }
            self.cap = RenderLevel(rawValue: max(0, level.rawValue - 1)) ?? .off
            self.retryAt = ProcessInfo.processInfo.systemUptime + 25
            self.clear()
        }
        volume.onChange = { [weak self] in
            guard let self else { return }
            self.touch.connect(self.volume.renderer)
        }
        configure(screen)
        w.orderFrontRegardless()
    }

    func configure(_ screen: NSScreen) {
        let id = (screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber)?.uint32Value
        let newDevice = id.flatMap { CGDirectDisplayCopyCurrentMetalDevice($0) }
        if device?.registryID != newDevice?.registryID { clear(); cap = .full; retryAt = 0 }
        device = newDevice
        if screen.frame != screenFrame { wallpaperReady = false; screenFrame = screen.frame }
        window.setFrame(screen.frame, display: false)
        touch.setFrame(screen.frame, display: false)
        signature.setFrameOrigin(NSPoint(x: screen.visibleFrame.minX - screen.frame.minX + 24,
                                         y: screen.visibleFrame.minY - screen.frame.minY + 18))
        colorMotion = screen.colorSpace?.colorSpaceModel == .rgb && screen.depth.bitsPerSample >= 8
                      && screen.maximumFramesPerSecond >= 24
    }

    func observation(_ meter: MacResources, activeSession: Bool) -> [String: Any] {
        let now = ProcessInfo.processInfo.systemUptime
        let usable = activeSession && visible
        if !usable || now >= expiry { clear() }
        if now >= retryAt { cap = .full }
        var sample = meter.sample(device: device, output: usable, active: volume.level, frameLoad: volume.renderer?.frameLoad,
                                  cap: cap, pixels: content.convertToBacking(content.bounds).size)
        let workspace = NSWorkspace.shared
        sample["screen_visible"] = usable
        if usable,let engine=volume.renderer {
            sample["particles"]=engine.sense.snapshot(holding:engine.holding,moving:true)
        } else if usable,let flat {sample["particles"]=flat.bodyObservation()}
        sample["reduce_motion"] = workspace.accessibilityDisplayShouldReduceMotion
        sample["color_motion"] = colorMotion && !workspace.accessibilityDisplayShouldIncreaseContrast
        sample["flat_load"] = flat?.frameLoad
        let frame = volume.renderer?.frameLoad.map { String(format: "%.2f", $0) } ?? "—"
        let planar = flat?.frameLoad.map { String(format: "%.2f", $0) } ?? "—"
        measurements = "Metal=\(device != nil) cap=\(cap.rawValue) idle=\(Int(sample["idle_pct"] as? Double ?? 0)) " +
                       "RAM=\((sample["ram_mib"] as? NSNumber)?.intValue ?? 0) heat=\(sample["heat"] as? Int ?? 0) " +
                       "pressure=\(meter.pressure) frame=\(frame) flat=\(planar)"
        measured = sample["idle_pct"] != nil && sample["ram_mib"] != nil
        lowMemory = ((sample["ram_mib"] as? NSNumber)?.intValue ?? 0) < 256 || meter.pressure > 0
        if sample["heat"] as? Int == 3 || sample["pressure"] as? Int == 2 || workspace.accessibilityDisplayShouldReduceMotion {
            volume.stop(); flat?.stop(); signature.stopGlint()
        }
        return sample
    }

    func display(_ plan: DesktopPlan, scene: MotionFrame, title: String, until: Double) {
        expiry = until
        let now = ProcessInfo.processInfo.systemUptime
        if scene.form == "self" && measured && !wallpaperReady && now >= wallpaperRetryAt, let screen = window.screen {
            do {
                #if !CHECK_DESK
                try DesktopWallpaper.install(screen: screen, scene: scene, title: title, lowMemory: lowMemory)
                #endif
                wallpaperReady = true
            } catch {
                wallpaperRetryAt = now + 60
                NSLog("BOGOM: %@", error.localizedDescription)
            }
        }
        guard plan.supported, permitted, plan.mode != .off else { clear(); return }
        if mode != plan.mode {
            log.info("Режим \(plan.mode.rawValue, privacy: .public). \(self.measurements, privacy: .public)")
        }
        mode = plan.mode
        setMotionActive(mode == .volume || mode == .flat)
        if mode == .volume {
            removeFlat()
            volume.accept(scene, forget: false)
            volume.allow(plan.particles, device: device, until: until)
        } else {
            volume.stop()
            if flat == nil {
                let view = FlatPresenceView(frame: content.bounds)
                view.autoresizingMask = [.width, .height]
                view.canAnimate = { [weak self] in self?.permitted == true }
                content.addSubview(view, positioned: .below, relativeTo: signature)
                flat = view
            }
            flat?.show(scene, points: plan.points, fps: plan.fps)
            if let flat { touch.connectFlat(flat) }
        }
        signature.isHidden = false
        let glint = plan.glint && volume.level == plan.particles.level
        signature.show(title, glint: glint)
        let state = mode == .volume && volume.level == .off ? "подготовка 3D" : mode.rawValue
        let description = glint ? state + " · проблеск" : state
        signature.setAccessibilityHelp(description)
        window.title = title + " · " + description
    }

    private func removeFlat() {
        flat?.stop(); flat?.removeFromSuperview(); flat = nil
    }
    // У видимой заказанной анимации должны приходить кадры. Обычный сон Mac разрешён.
    private func setMotionActive(_ active: Bool) {
        if active, activity == nil {
            activity = ProcessInfo.processInfo.beginActivity(options: .userInitiatedAllowingIdleSystemSleep,
                                                             reason: "Анимация видимого рабочего стола BOGOM")
        } else if !active, let previous = activity {
            ProcessInfo.processInfo.endActivity(previous); activity = nil
        }
    }
    func clear() {
        expiry = 0; mode = .off
        setMotionActive(false)
        volume.stop(); removeFlat(); touch.stop()
        signature.show("", glint: false); signature.isHidden = true
        window.title = "BOGOM Desktop"
    }
    func close() { clear(); touch.close(); window.orderOut(nil); window.close() }
    func checkWallpaperOnCurrentSpace() { wallpaperReady = false; wallpaperRetryAt = 0 }
}

final class DesktopHost: NSObject, NSApplicationDelegate {
    private let meter = MacResources()
    private var presets=[String:[[Int]]]()
    private var chat: DesktopChat!
    private var outputs: [String: DesktopOutput] = [:]
    private var child: Process?, input: FileHandle?, timer: Timer?
    private var resources: URL!, sequence = 0, pending: (id: Int, time: Double)?
    private var awake = true, activeSession = true, retryAt = 0.0
    private var observers: [(NotificationCenter, NSObjectProtocol)] = []
    private var now: Double { ProcessInfo.processInfo.systemUptime }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        resources = Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("Resources")
        presets=CustomDust.presets(resources)
        chat = DesktopChat(resources)
        chat.refresh = { [weak self] in self?.poll() }
        #if CHECK_DESK
        checkDesktop()
        #endif
        let ws = NSWorkspace.shared.notificationCenter
        observe(ws, NSWorkspace.screensDidSleepNotification) { $0.awake = false; $0.chat.suspend(); $0.invalidate() }
        observe(ws, NSWorkspace.screensDidWakeNotification) { $0.awake = true; $0.reconcile() }
        observe(ws, NSWorkspace.sessionDidResignActiveNotification) { $0.activeSession = false; $0.chat.suspend(); $0.invalidate() }
        observe(ws, NSWorkspace.sessionDidBecomeActiveNotification) { $0.activeSession = true; $0.reconcile() }
        observe(.default, NSApplication.didChangeScreenParametersNotification) { $0.reconcile() }
        observe(ws, NSWorkspace.activeSpaceDidChangeNotification) { host in
            for output in host.outputs.values { output.checkWallpaperOnCurrentSpace() }
            host.reconcile()
        }
        observe(ws, NSWorkspace.accessibilityDisplayOptionsDidChangeNotification) { $0.invalidate(); $0.poll() }
        meter.onPressure = { [weak self] in self?.invalidate(); self?.poll() }
        reconcile()
        let pulse = Timer(timeInterval: 1, repeats: true) { [weak self] _ in self?.poll() }
        pulse.tolerance = 0.10; RunLoop.main.add(pulse, forMode: .common); timer = pulse
    }
    private func observe(_ center: NotificationCenter, _ name: Notification.Name, _ action: @escaping (DesktopHost) -> Void) {
        let token = center.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
            if let self { action(self) }
        }
        observers.append((center, token))
    }
    private func reconcile() {
        invalidate()
        if awake && activeSession { chat.layout() }
        var current = Set<String>()
        for screen in NSScreen.screens {
            guard let id = screen.deviceDescription[NSDeviceDescriptionKey("NSScreenNumber")] as? NSNumber else { continue }
            let key = id.stringValue; current.insert(key)
            if let output = outputs[key] { output.configure(screen) }
            else { outputs[key] = DesktopOutput(screen: screen, shader: resources.appendingPathComponent("Presence.metal")) }
        }
        for key in Set(outputs.keys).subtracting(current) { outputs.removeValue(forKey: key)?.close() }
        poll()
    }
    private func invalidate() {
        pending = nil
        for output in outputs.values { output.clear() }
    }
    private func disconnect() {
        invalidate(); try? input?.close(); input = nil
        let previous = child; child = nil
        // EOF даёт драйверу время завершить транзакцию моторной памяти.
        if let previous,previous.isRunning {
            DispatchQueue.main.asyncAfter(deadline:.now()+1) {
                if previous.isRunning {previous.terminate()}
            }
        }
        retryAt = now + 3
    }
    private func startDriver() throws {
        let process = Process(), requests = Pipe(), replies = Pipe()
        let pinned = FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/BOGOM/CORE-v2/software/runtime/bin/python")
        process.executableURL = FileManager.default.isExecutableFile(atPath: pinned.path) ? pinned : URL(fileURLWithPath: "/usr/bin/python3")
        process.arguments = ["-E", "-s", "-B", resources.appendingPathComponent("src/BOGOM-CORE/v2/desktop_presence.py").path]
        #if CHECK_DESK
        let fixture=URL(fileURLWithPath:CommandLine.arguments[1]).deletingLastPathComponent()
        process.arguments?.append(contentsOf:["--test-memory",fixture.appendingPathComponent("pilot.sqlite3").path])
        #endif
        process.standardInput = requests; process.standardOutput = replies; process.standardError = FileHandle.nullDevice
        try process.run(); child = process; input = requests.fileHandleForWriting
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let handle = replies.fileHandleForReading
            var data = Data()
            while true {
                let chunk = handle.availableData
                if chunk.isEmpty { break }
                data.append(chunk)
                if data.count > 65536 { break }
                while let end = data.firstIndex(of: 10) {
                    let reply = try? JSONDecoder().decode(DesktopPacket.self, from: data[..<end])
                    DispatchQueue.main.async { [weak self] in
                        guard let self, self.child === process else { return }
                        if let reply { self.receive(reply) } else { self.disconnect() }
                    }
                    data.removeSubrange(...end)
                }
            }
            DispatchQueue.main.async { [weak self] in
                if self?.child === process { self?.disconnect() }
            }
        }
    }
    private func poll() {
        guard awake, activeSession, !outputs.isEmpty else { invalidate(); return }
        if let pending {
            if now - pending.time < 2 { return }
            disconnect(); return
        }
        do {
            if child == nil {
                guard now >= retryAt else { return }
                try startDriver()
            }
            sequence += 1
            var samples = outputs.mapValues { $0.observation(meter, activeSession: awake && activeSession) }
            let count = samples.values.filter { $0["screen_visible"] as? Bool == true }.count
            if count > 1 {
                for id in Array(samples.keys) {
                    for field in ["ram_mib", "graphics_mib"] {
                        if let n = samples[id]?[field] as? NSNumber { samples[id]?[field] = n.uint64Value / UInt64(count) }
                    }
                }
            }
            var request: [String:Any] = ["sequence": sequence, "screens": samples]
            request["turn"] = chat.turn
            if chat.turn != nil { request["presets"]=presets }
            // Один образ на нескольких мониторах даёт один поток измерений.
            for id in outputs.keys.sorted() {
                guard let out=outputs[id] else {continue}
                let feedback=out.volume.renderer?.motor.take() ?? out.flat?.motor.take()
                if request["motor"] == nil,let feedback {request["motor"]=feedback}
            }
            var data = try JSONSerialization.data(withJSONObject: request)
            data.append(10); pending = (sequence, now); try input?.write(contentsOf: data)
        } catch { disconnect() }
    }
    private func receive(_ packet: DesktopPacket) {
        guard let sent = pending, sent.id == packet.sequence else { return }
        pending = nil
        guard now - sent.time < 2, awake, activeSession, packet.scene.supported,
              !packet.title.isEmpty, packet.title.count <= 64, Set(packet.screens.keys) == Set(outputs.keys),
              packet.screens.values.allSatisfy({ $0.supported }) else { invalidate(); return }
        if let reply = packet.reply { chat.receive(reply) }
        else if chat.turn != nil { DispatchQueue.main.async { [weak self] in self?.poll() } }
        for (id, plan) in packet.screens {
            outputs[id]?.display(plan, scene: packet.scene, title: packet.title, until: sent.time + 3)
        }
    }
    func applicationWillTerminate(_ notification: Notification) {
        chat?.suspend()
        timer?.invalidate()
        for (center, token) in observers { center.removeObserver(token) }
        disconnect()
        for out in outputs.values { out.close() }
    }
}

#if CHECK_DESK
extension DesktopHost {
    func checkDesktop() {
        var index = 0
        var start=ProcessInfo.processInfo.systemUptime
        let tests = ["превратись в паука","покажи опыт","сколько в тебе частиц","стань птицей","покажи скелет","чему ты научился","где твое тело","замри","чему ты научился","продолжай","выключи обучение","покажи опыт","включи обучение","превратись в осьминога","как устроено тело","где ты","покажи опыт","стань волком","покажи опыт","стань птицей","покажи опыт","вернись","из чего ты состоишь"]
        chat.verified = { [weak self] q,a in
            guard let self else { return }
            print(q, "→", a, "seconds", ProcessInfo.processInfo.systemUptime-start); fflush(stdout)
            index += 1
            DispatchQueue.main.asyncAfter(deadline:.now()+(["стань птицей","превратись в осьминога","стань волком","выключи обучение","замри","где ты","вернись"].contains(tests[index-1]) ? 2.2 : 0.4)) {
                start = ProcessInfo.processInfo.systemUptime
                if index == tests.count {
                    print("Outputs",self.outputs.values.map { $0.window.title })
                    for out in self.outputs.values {
                        print("interaction",out.touch.isVisible,out.touch.input.engine != nil,out.touch.input.flat != nil)
                    }
                    NSApp.terminate(nil)
                } else { self.chat.check(tests[index]) }
            }
        }
        DispatchQueue.main.asyncAfter(deadline:.now()+1) { self.chat.check(tests[0]) }
    }
}
#endif
