import AppKit
import Darwin
import Metal

enum RenderLevel: Int, Decodable {
    case off, light, balanced, full
}

struct ParticlePlan: Decodable, Equatable {
    let level: RenderLevel
    let capacity, count, fps, edge: Int
    let sizeMin, sizeMax: Float
    let halo: Bool
    enum CodingKeys: String, CodingKey {
        case level, capacity, count, fps, edge, halo, sizeMin = "size_min", sizeMax = "size_max"
    }
    static let off = ParticlePlan(level: .off, capacity: 0, count: 0, fps: 0, edge: 0,
                                  sizeMin: 0, sizeMax: 0, halo: false)
    var supported: Bool {
        if level == .off { return self == .off }
        // Индекс заготовки передаётся в Metal как точное целое во Float.
        return (1...(1 << 24)).contains(capacity) && (1...capacity).contains(count)
            && (1...60).contains(fps) && (64...4096).contains(edge)
            && sizeMin > 0 && sizeMin <= sizeMax && sizeMax <= 32
    }
}

// Два замера процессора нужны до первого разрешения рисовать. Сведения о графике
// берутся у устройства, обслуживающего этот экран. Изображение экрана не читается.
final class MacResources {
    private var lastTicks: (time: Double, ticks: [UInt32])?
    private var measuredIdle: Double?
    private var pressureEvent = 0
    private let events: DispatchSourceMemoryPressure
    var onPressure: (() -> Void)?

    init() {
        events = DispatchSource.makeMemoryPressureSource(eventMask: [.normal, .warning, .critical], queue: .main)
        events.setEventHandler { [weak self] in
            guard let self else { return }
            let event = self.events.data
            self.pressureEvent = event.contains(.critical) ? 2 : event.contains(.warning) ? 1 : 0
            self.onPressure?()
        }
        events.resume()
    }

    deinit { events.cancel() }

    private func cpuIdle(_ host: host_t, now: Double) -> Double? {
        var stats = host_cpu_load_info_data_t()
        var count = mach_msg_type_number_t(MemoryLayout.size(ofValue: stats) / MemoryLayout<integer_t>.size)
        let capacity = Int(count)
        let result = withUnsafeMutablePointer(to: &stats) {
            $0.withMemoryRebound(to: integer_t.self, capacity: capacity) {
                host_statistics(host, HOST_CPU_LOAD_INFO, $0, &count)
            }
        }
        guard result == KERN_SUCCESS else { lastTicks = nil; measuredIdle = nil; return nil }
        let ticks = [stats.cpu_ticks.0, stats.cpu_ticks.1, stats.cpu_ticks.2, stats.cpu_ticks.3]
        if let last = lastTicks, now - last.time < 0.20 { return measuredIdle }
        defer { lastTicks = (now, ticks) }
        guard let last = lastTicks, now - last.time <= 4 else { measuredIdle = nil; return nil }
        let deltas = zip(ticks, last.ticks).map { Double($0 &- $1) }
        let total = deltas.reduce(0, +)
        measuredIdle = total > 0 ? 100 * deltas[Int(CPU_STATE_IDLE)] / total : nil
        return measuredIdle
    }

    private func availableMiB(_ host: host_t) -> UInt64? {
        var stats = vm_statistics64_data_t()
        var count = mach_msg_type_number_t(MemoryLayout.size(ofValue: stats) / MemoryLayout<integer_t>.size)
        let capacity = Int(count)
        let result = withUnsafeMutablePointer(to: &stats) {
            $0.withMemoryRebound(to: integer_t.self, capacity: capacity) {
                host_statistics64(host, HOST_VM_INFO64, $0, &count)
            }
        }
        var page: vm_size_t = 0
        guard result == KERN_SUCCESS, host_page_size(host, &page) == KERN_SUCCESS else { return nil }
        return (UInt64(stats.free_count) + UInt64(stats.inactive_count)) * UInt64(page) / 1_048_576
    }

    var pressure: Int {
        var level: Int32 = 0
        var size = MemoryLayout.size(ofValue: level)
        guard sysctlbyname("kern.memorystatus_vm_pressure_level", &level, &size, nil, 0) == 0 else {
            return pressureEvent
        }
        let kernel = level >= 4 ? 2 : level >= 2 ? 1 : 0
        return max(kernel, pressureEvent)
    }

    func sample(device: MTLDevice?, output: Bool, active: RenderLevel, frameLoad: Double?,
                cap: RenderLevel, pixels: CGSize? = nil) -> [String: Any] {
        let info = ProcessInfo.processInfo
        let host = mach_host_self()
        defer { mach_port_deallocate(mach_task_self_, host) }
        let heat: Int
        switch info.thermalState {
        case .nominal: heat = 0
        case .fair: heat = 1
        case .serious: heat = 2
        case .critical: heat = 3
        @unknown default: heat = 3
        }
        var data: [String: Any] = ["output": output && device != nil, "active": active.rawValue,
                                   "cap": cap.rawValue, "cores": info.activeProcessorCount,
                                   "pressure": pressure, "heat": heat, "economy": info.isLowPowerModeEnabled]
        data["ram_mib"] = availableMiB(host)
        data["idle_pct"] = cpuIdle(host, now: info.systemUptime)
        data["frame_load"] = frameLoad
        let validSide = CGFloat(1)...CGFloat(1 << 24)
        if let pixels, validSide.contains(pixels.width), validSide.contains(pixels.height) {
            data["width_px"] = Int(pixels.width.rounded(.up))
            data["height_px"] = Int(pixels.height.rounded(.up))
        }
        if let device {
            let budget = device.recommendedMaxWorkingSetSize
            let used = UInt64(device.currentAllocatedSize)
            data["graphics_mib"] = (budget > used ? budget - used : 0) / 1_048_576
            data["max_buffer_bytes"] = device.maxBufferLength
        }
        return data
    }
}
