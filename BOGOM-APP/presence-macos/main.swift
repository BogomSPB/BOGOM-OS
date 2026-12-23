import AppKit
import MetalKit

let args=CommandLine.arguments
if Bundle.main.bundleIdentifier == "ru.bogom.presence.desktop" {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    let desktop = DesktopHost(); app.delegate = desktop; app.run()
} else if args.count==6 && args[1]=="--render" {
    do {
        guard let d=MTLCreateSystemDefaultDevice(), let resources=Bundle.main.resourceURL,
              let w=Int(args[4]),let h=Int(args[5]) else {throw RenderError("Metal или размер кадра недоступен")}
        let budget = try BatchBudget(device:d, bundle:resources, width:w, height:h)
        defer { budget.close() }
        let frames=try JSONDecoder().decode([MotionFrame].self,from:Data(contentsOf:URL(fileURLWithPath:args[2])))
        guard let first = frames.first else {throw RenderError("Нет кадров для записи")}
        let initial = try budget.choose(first)
        let engine = try PresenceRenderer(hardware:DustHardware(device:d,shader:resources.appendingPathComponent("Presence.metal")))
        try budget.adjust(engine, scene:first, to:initial)
        try engine.export(frames:frames,to:URL(fileURLWithPath:args[3]),width:w,height:h) { try budget.adjust(engine, scene:$0) }
    } catch {fputs("\(error.localizedDescription)\n",stderr);exit(1)}
} else {
    DistributedNotificationCenter.default().postNotificationName(Notification.Name("ru.bogom.presence.focus"), object:nil, userInfo:nil, deliverImmediately:true)
}
