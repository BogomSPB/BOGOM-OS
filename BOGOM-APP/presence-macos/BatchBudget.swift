import Foundation
import Metal

// Экспорт явно направлен в файл и возможен без монитора. Оценку ресурсов
// выполняет тот же модуль CORE, что и при выводе на экран.
final class BatchBudget {
    private let process = Process(), requests = Pipe(), replies = Pipe()
    private let resources = MacResources()
    private let device: MTLDevice
    private let pixels: CGSize
    private var cap = RenderLevel.full
    private var measured = 0.0
    private var sample: [String: Any] = [:]

    init(device: MTLDevice, bundle: URL, width: Int, height: Int) throws {
        guard (64...2048).contains(width), (64...2048).contains(height) else {
            throw RenderError("Недопустимый размер видео")
        }
        self.device = device
        self.pixels = CGSize(width: width, height: height)
        let home = FileManager.default.homeDirectoryForCurrentUser
        let candidates = [home.appendingPathComponent("Library/Application Support/BOGOM/CORE-v2/software/runtime/bin/python"),
                          URL(fileURLWithPath: "/usr/bin/python3")]
        process.executableURL = candidates.first { FileManager.default.isExecutableFile(atPath: $0.path) }
        process.arguments = ["-E", "-s", "-B", bundle.appendingPathComponent("src/BOGOM-CORE/v2/presence_budget.py").path, "--batch"]
        process.standardInput = requests; process.standardOutput = replies
        process.standardError = FileHandle.nullDevice
        _ = resources.sample(device: device, output: true, active: .off, frameLoad: nil, cap: cap)
        try process.run()
        Thread.sleep(forTimeInterval: 0.30)
    }

    func close() {
        try? requests.fileHandleForWriting.close()
        if process.isRunning { process.terminate() }
        process.waitUntilExit()
    }

    func choose(_ scene: MotionFrame, renderer: PresenceRenderer? = nil) throws -> ParticlePlan {
        let now = ProcessInfo.processInfo.systemUptime
        if sample.isEmpty || now - measured >= 1 {
            sample = resources.sample(device: device, output: true, active: renderer?.level ?? .off,
                                      frameLoad: renderer?.frameLoad, cap: cap, pixels: pixels)
            measured = now
        }
        sample["active"] = (renderer?.level ?? .off).rawValue
        sample["frame_load"] = renderer?.frameLoad
        sample["cap"] = cap.rawValue
        let frame = try JSONSerialization.jsonObject(with: JSONEncoder().encode(scene))
        var data = try JSONSerialization.data(withJSONObject: ["resources": sample, "scene": frame])
        data.append(10)
        guard process.isRunning else { throw RenderError("Оценка ресурсов недоступна") }
        try requests.fileHandleForWriting.write(contentsOf: data)
        let read = replies.fileHandleForReading
        var descriptor = pollfd(fd: read.fileDescriptor, events: Int16(POLLIN), revents: 0)
        guard poll(&descriptor, 1, 2000) == 1,
              let plan = try? JSONDecoder().decode(ParticlePlan.self, from: read.availableData),
              plan.supported, plan.level != .off
        else { throw RenderError("Сейчас недостаточно ресурсов для записи образа") }
        return plan
    }

    func adjust(_ renderer: PresenceRenderer, scene: MotionFrame, to proposed: ParticlePlan? = nil) throws {
        var plan = try proposed ?? choose(scene, renderer: renderer)
        while renderer.plan != plan {
            if renderer.plan.capacity == plan.capacity, let cloud = renderer.cloud {
                renderer.use(plan, cloud: cloud)
                return
            }
            do {
                let cloud = try renderer.hardware.cloud(for: plan)
                renderer.use(plan, cloud: cloud)
            } catch {
                cap = RenderLevel(rawValue: plan.level.rawValue - 1) ?? .off
                plan = try choose(scene, renderer: renderer)
            }
        }
    }
}
