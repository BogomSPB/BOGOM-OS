import AppKit
import MetalKit
import simd

struct MotionFrame: Codable {
    let form: String
    let energy: Float
    let pace: Float
    let warmth: Float
    var schema: String?
    var intent: String?
    var geometry: FormGeometry?
    var time: Double?
    var angle: Float?
    var cloud: Int?
    var behavior: String?
    var paused: Bool?
    var guide: Bool?
    var motor: MotorPlan?
    var revision:Int?
    var offset:[Float]?
    var program: Behavior {
        if form=="wolf" { return .walk }
        if form=="bird" { return .flight }
        return Behavior.parse(behavior)
    }

    var supported: Bool {
        if let motor,(!motor.valid || cloud != motor.cloud || CustomDust.lookup(cloud)?.skeleton?.bones.count != motor.model.count) {return false}
        if form == "generated" && CustomDust.lookup(cloud) == nil { return false }
        guard (-1.6...1.6).contains(angle ?? 0), schema == "bogom.presence.1", let g = geometry, let intent,
              ["neutral", "home", "show"].contains(intent), formIDs[form] != nil,
              (0...1).contains(energy), (0...1).contains(warmth), (0.3...2).contains(pace) else { return false }
        return [g.aperture, g.twist, g.folds, g.stretch, g.lean, g.filament, g.hue, g.tilt]
            .allSatisfy { (0...1).contains($0) }
    }
}

struct FormGeometry: Codable, Equatable {
    let aperture, twist, folds, stretch: Float
    let lean, filament, hue, tilt: Float
    static let resting = FormGeometry(aperture: 0.70, twist: 0.62, folds: 0.41, stretch: 0.47,
                                      lean: 0.59, filament: 0.68, hue: 0.47, tilt: 0.57)
    var shape: SIMD4<Float> { .init(aperture, twist, folds, stretch) }
    var detail: SIMD4<Float> { .init(lean, filament, hue, tilt) }
}

// Координаты в метрах. Наблюдатель передаёт две матрицы, общие для всех точек одного вида.
struct SceneCamera {
    let viewFromWorld: simd_float4x4
    let clipFromView: simd_float4x4

    static func orbit(aspect: Float, yaw: Float, pitch: Float, zoom: Float) -> SceneCamera {
        let tilt = simd_quatf(angle: -pitch, axis: SIMD3<Float>(1, 0, 0))
        let turn = simd_quatf(angle: yaw, axis: SIMD3<Float>(0, 1, 0))
        var view = simd_float4x4(tilt * turn)
        view.columns.3 = .init(0, 0, -1.60, 1)
        let near: Float = 0.025, far: Float = 30, f: Float = 2.67 / zoom
        let z = far / (near - far)
        let projection = simd_float4x4(columns: (
            .init(f/aspect, 0, 0, 0), .init(0, f, 0, 0),
            .init(0, 0, z, -1), .init(0, 0, near*z, 0)))
        return SceneCamera(viewFromWorld: view, clipFromView: projection)
    }
}

private let formIDs = ["self": 0, "seed": 0, "bird": 1, "flower": 2, "lantern": 3, "shell": 4, "generated": 5, "wolf": 6]
private struct SceneUniforms {
    var screen: SIMD4<Float>
    var forms: SIMD4<Float>
    var view: SIMD4<Float>
    var grain = SIMD4<Float>.zero
    var shape = FormGeometry.resting.shape
    var detail = FormGeometry.resting.detail
    var rig = SIMD4<UInt32>.zero
    var contact = SIMD4<Float>.zero
    var routeA = SIMD4<Float>.zero, routeB = SIMD4<Float>.zero
    var programs = SIMD4<Float>.zero, look = SIMD4<Float>.zero
    var viewFromWorld = matrix_identity_float4x4
    var clipFromView = matrix_identity_float4x4
}

final class DustHardware {
    let device: MTLDevice
    let queue: MTLCommandQueue
    let pipeline: MTLRenderPipelineState
    let dustPipeline: MTLRenderPipelineState
    let computer: MTLComputePipelineState
    init(device: MTLDevice, shader: URL) throws {
        self.device = device
        guard let commandQueue = device.makeCommandQueue() else { throw RenderError("Очередь Metal недоступна") }
        queue = commandQueue
        let source = try String(contentsOf: shader, encoding: .utf8)
        let library = try device.makeLibrary(source: source, options: nil)
        let descriptor = MTLRenderPipelineDescriptor()
        descriptor.vertexFunction = library.makeFunction(name: "fullScreen")
        descriptor.fragmentFunction = library.makeFunction(name: "backdrop")
        descriptor.colorAttachments[0].pixelFormat = .bgra8Unorm
        pipeline = try device.makeRenderPipelineState(descriptor: descriptor)
        descriptor.vertexFunction = library.makeFunction(name: "dust")
        descriptor.fragmentFunction = library.makeFunction(name: "lightGrain")
        descriptor.colorAttachments[0].isBlendingEnabled = true
        descriptor.colorAttachments[0].sourceRGBBlendFactor = .one
        descriptor.colorAttachments[0].destinationRGBBlendFactor = .one
        descriptor.colorAttachments[0].sourceAlphaBlendFactor = .zero
        descriptor.colorAttachments[0].destinationAlphaBlendFactor = .one
        dustPipeline = try device.makeRenderPipelineState(descriptor:descriptor)
        guard let function=library.makeFunction(name:"seedDust") else { throw RenderError("Нет программы частиц") }
        computer=try device.makeComputePipelineState(function:function)
    }

    func cloud(for plan: ParticlePlan) throws -> MTLBuffer {
        guard plan.supported && plan.level != .off else { throw RenderError("Отрисовка приостановлена") }
        let total = plan.capacity * 5
        guard total*32 <= device.maxBufferLength,
              let buffer=device.makeBuffer(length:total*32,options:.storageModePrivate),
              let command=queue.makeCommandBuffer(),let seed=command.makeComputeCommandEncoder() else {
            throw RenderError("Не удалось подготовить облако частиц")
        }
        seed.setComputePipelineState(computer)
        var resting=SceneUniforms(screen:.zero, forms:.zero, view:.init(Float(plan.capacity),0,0,0))
        seed.setBuffer(buffer,offset:0,index:0)
        seed.setBytes(&resting,length:MemoryLayout<SceneUniforms>.stride,index:1)
        let group = min(computer.threadExecutionWidth * 4, computer.maxTotalThreadsPerThreadgroup)
        seed.dispatchThreadgroups(MTLSize(width:(total + group - 1) / group,height:1,depth:1),
                                  threadsPerThreadgroup:MTLSize(width:group,height:1,depth:1))
        seed.endEncoding();command.commit();command.waitUntilCompleted()
        if let error=command.error {throw error}
        return buffer
    }
}

final class PresenceRenderer: NSObject, MTKViewDelegate {
    let hardware: DustHardware
    private(set) var plan = ParticlePlan.off
    var level: RenderLevel { plan.level }
    private(set) var cloud: MTLBuffer?
    private var oldDust: CustomDust?, liveDust: CustomDust?, nextDust: CustomDust?
    private var previous = 0, current = 0, requested = 0
    private var transition = 1.0, lastTime: Double?
    private var turn: Float = 0, targetTurn: Float = 0
    private var motion = 0.0
    private var coast:Float = 0
    var holding = false {
        didSet { if oldValue && !holding { coast=0.7 } }
    }
    var picking: ((MTLBuffer)->Void)?
    var manualYaw: Float = 0, manualPitch: Float = 0
    private var paused = false
    let motor=VirtualMotor()
    let sense=ParticleSense()
    private var correction=SIMD2<Float>.zero, requestedShift=SIMD2<Float>.zero
    private var guide=false
    private var firstMode = Behavior.still, mode = Behavior.still, wantedMode = Behavior.still
    private var firstClock: Float = 0, clock: Float = 0
    func resetView() { manualYaw = 0; manualPitch = 0 }
    func orbit(_ x: Float,_ y: Float) {
        manualYaw = (manualYaw+x).truncatingRemainder(dividingBy:2 * Float.pi)
        manualPitch = min(1.47,max(-1.47,manualPitch+y))
    }
    private var breath = 0.0, energy: Float = 0, warmth: Float = 0.30, pace: Float = 0.76
    private var targetEnergy: Float = 0, targetWarmth: Float = 0.30, targetPace: Float = 0.76
    private var shape = FormGeometry.resting.shape, detail = FormGeometry.resting.detail
    private var targetGeometry = FormGeometry.resting
    private let baseline = ProcessInfo.processInfo.systemUptime
    private var generation = 0, samples = 0
    private var averageLoad = 0.0, completedAt = 0.0, waitingSince: Double?
    private var inFlight = 0
    private let slots = DispatchSemaphore(value: 2)
    var yaw: Float = -0.07, pitch: Float = 0.07, zoom: Float = 0.94
    var reduceMotion = false
    var canDraw: (() -> Bool)?
    var onFailure: (() -> Void)?

    init(hardware: DustHardware) { self.hardware = hardware; super.init() }

    func use(_ plan: ParticlePlan, cloud: MTLBuffer?) {
        if self.plan.level == plan.level && self.cloud === cloud {
            self.plan = plan
            return
        }
        self.plan = plan
        self.cloud = cloud
        generation += 1
        samples = 0; averageLoad = 0; waitingSince = nil; completedAt = 0; inFlight = 0
    }

    var frameLoad: Double? {
        let now = ProcessInfo.processInfo.systemUptime
        if let waitingSince, now - waitingSince > 1 { return 1 }
        // Пауза между запрошенными кадрами не означает занятость GPU.
        return samples >= 3 && now - completedAt < 3 ? averageLoad : nil
    }

    private func record(duration: Double) {
        let load = min(100, max(0, duration * Double(plan.fps)))
        averageLoad = samples == 0 ? load : 0.85 * averageLoad + 0.15 * load
        samples += 1
        completedAt = ProcessInfo.processInfo.systemUptime
    }

    func accept(_ f: MotionFrame, forget: Bool = false) {
        if (f.angle ?? 0) != targetTurn { resetView() }
        paused = f.paused == true
        guide = f.guide == true
        wantedMode = f.program
        targetTurn = f.angle ?? 0
        if forget { turn = targetTurn }
        nextDust = CustomDust.lookup(f.cloud)
        motor.configure(f.motor)
        sense.begin(f.revision ?? 0)
        if let shift=f.offset,shift.count==2,shift.allSatisfy({abs($0)<=0.12}) {
            requestedShift=SIMD2(shift[0],shift[1])
        } else { requestedShift = .zero }
        requested = nextDust != nil ? 5 : (f.form == "wolf" ? 6 : min(4,formIDs[f.form] ?? 0))
        targetGeometry = f.geometry ?? .resting
        targetEnergy = max(0, min(f.energy, 1))
        targetWarmth = max(0, min(f.warmth, 1))
        targetPace = max(0.3, min(f.pace, 2))
        if forget {
            firstMode = wantedMode; mode = wantedMode
            oldDust = nextDust; liveDust = nextDust
            previous = requested; current = requested; transition = 1
            energy = targetEnergy; warmth = targetWarmth; pace = targetPace
            shape = targetGeometry.shape; detail = targetGeometry.detail
            breath = 0
        }
    }

    func render(texture: MTLTexture, at time: Double, camera: SceneCamera? = nil,
                drawable: MTLDrawable? = nil, wait: Bool = false) throws {
        guard let cloud, level != .off else { throw RenderError("Отрисовка приостановлена") }
        let start = ProcessInfo.processInfo.systemUptime
        let dt = min(0.16, max(0, time - (lastTime ?? time)))
        lastTime = time
        let smooth = Float(1 - exp(-dt * 4))
        energy += (targetEnergy - energy) * smooth
        warmth += (targetWarmth - warmth) * smooth
        pace += (targetPace - pace) * smooth
        let growth: Float = reduceMotion ? 1 : Float(1 - exp(-dt * 2.4))
        shape += (targetGeometry.shape - shape) * growth
        detail += (targetGeometry.detail - detail) * growth
        if (requested != current || liveDust !== nextDust || mode != wantedMode) && transition >= 1 {
            firstMode = mode; mode = wantedMode
            firstClock = clock; clock = 0
            resetView()
            oldDust = liveDust; liveDust = nextDust
            previous = current; current = requested; transition = 0
        }
        transition = min(1, transition + dt / 1.5)
        if reduceMotion { transition = 1 }
        turn += (targetTurn - turn) * growth
        let advance = reduceMotion || paused || holding ? 0.0 : dt * Double(pace) / 0.76
        if !holding && !paused && mode != .still && mode != .sway {
            coast=max(0,coast-Float(dt))
            if coast<=0 {
                let fade=Float(exp(-dt*3.2))
                manualYaw=atan2(sin(manualYaw),cos(manualYaw))*fade; manualPitch*=fade
            }
        }
        motion += advance
        firstClock += Float(advance); clock += Float(advance)
        breath += advance * 0.76 * 1.28
        if transition >= 1 { previous = current; oldDust = liveDust; firstMode = mode; firstClock = clock }
        let phase = Float(transition * transition * (3 - 2*transition))
        let sway = reduceMotion ? Float(0) : 0.12 * sin(Float(motion) * 0.37)
        let observer = camera ?? SceneCamera.orbit(aspect: Float(texture.width)/Float(texture.height),
                                                   yaw: yaw+sway+turn+manualYaw, pitch: pitch+manualPitch, zoom: zoom)
        var u = SceneUniforms(screen: .init(Float(texture.width), Float(texture.height), reduceMotion ? 0 : Float(motion), reduceMotion ? 0 : Float(breath)),
                              forms: .init(Float(previous), Float(current), phase, energy),
                              view: .init(Float(plan.capacity), 0, zoom, warmth),
                              grain: .init(plan.sizeMin, plan.sizeMax, 0, 0), shape: shape, detail: detail,
                              viewFromWorld: observer.viewFromWorld, clipFromView: observer.clipFromView)
        let aspect = Float(texture.width)/Float(texture.height)
        let path = WalkPath(aspect:aspect)
        u.routeA = Travel.pose(firstMode,firstClock,path,aspect,previous==6)
        u.routeB = Travel.pose(mode,clock,path,aspect,current==6)
        u.programs = .init(Float(firstMode.rawValue),Float(mode.rawValue),firstClock,clock)
        let rigA = oldDust?.skeleton, rigB = liveDust?.skeleton
        if let rigA, firstMode == .walk { u.routeA=rigA.travel(firstClock,path:path) }
        if let rigB, mode == .walk { u.routeB=rigB.travel(clock,path:path) }
        u.rig = .init(UInt32(rigA?.bones.count ?? 0),UInt32(rigB?.bones.count ?? 0),guide ? 1:0,0)
        var matrices=cloud
        if rigA != nil || rigB != nil {
            let together = rigA === rigB && firstClock == clock
            var poses:[BonePose] = together ? [] : (rigA?.solve(firstClock,firstMode,path) ?? [])
            if let rigB {
                u.rig.w=UInt32(poses.count)
                let target=rigB.solve(clock,mode,path)
                poses += liveDust === nextDust ? motor.track(rigB,target,clock) : target
            }
            guard let packed=poses.withUnsafeBytes({ bytes in
                hardware.device.makeBuffer(bytes:bytes.baseAddress!,length:bytes.count,options:.storageModeShared)
            }) else { throw RenderError("Недостаточно памяти для движения суставов") }
            matrices=packed
        }
        let skinA=try rigA?.buffer(hardware.device) ?? cloud
        let skinB=try rigB?.buffer(hardware.device) ?? cloud
        var jointBuffer = cloud
        if previous==6 || current==6 {
            let joints = WolfRig.bones(current==6 ? clock : firstClock,path:path)
            guard let packed = joints.withUnsafeBytes({ bytes in
                hardware.device.makeBuffer(bytes:bytes.baseAddress!,length:bytes.count,options:.storageModeShared)
            }) else { throw RenderError("Не удалось передать положение лап") }
            jointBuffer = packed
        }
        let pick = picking == nil ? nil : hardware.device.makeBuffer(length:128*80*4,options:.storageModeShared)
        if let pick { memset(pick.contents(),0,pick.length) }
        let bodyRevision=sense.serial
        if !holding && !paused {correction += (requestedShift-correction)*smooth}
        u.grain.z=correction.x; u.grain.w=correction.y
        if !reduceMotion {u.contact=sense.pulse()}
        u.look = .init(turn+manualYaw,manualPitch,aspect,pick == nil ? 0 : 1)
        let from = try oldDust?.buffer(hardware.device) ?? cloud
        let to = try liveDust?.buffer(hardware.device) ?? cloud
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = texture
        pass.colorAttachments[0].loadAction = .dontCare
        pass.colorAttachments[0].storeAction = .store
        guard let command = hardware.queue.makeCommandBuffer(), let encoder = command.makeRenderCommandEncoder(descriptor: pass) else {
            throw RenderError("Не удалось создать кадр Metal")
        }
        encoder.setRenderPipelineState(hardware.pipeline)
        encoder.setFragmentBytes(&u, length: MemoryLayout<SceneUniforms>.stride, index: 0)
        encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        encoder.setRenderPipelineState(hardware.dustPipeline)
        encoder.setVertexBuffer(cloud,offset:0,index:0)
        encoder.setVertexBuffer(from,offset:0,index:3)
        encoder.setVertexBuffer(to,offset:0,index:4)
        encoder.setVertexBuffer(jointBuffer,offset:0,index:5)
        encoder.setVertexBuffer(pick ?? cloud,offset:0,index:6)
        encoder.setVertexBuffer(matrices,offset:0,index:7)
        encoder.setVertexBuffer(skinA,offset:0,index:8)
        encoder.setVertexBuffer(skinB,offset:0,index:9)
        encoder.setVertexBytes(&u,length:MemoryLayout<SceneUniforms>.stride,index:1)
        for layer: UInt32 in (plan.halo ? [1,0] : [0]) {
            var value=layer
            encoder.setVertexBytes(&value,length:MemoryLayout<UInt32>.stride,index:2)
            encoder.drawPrimitives(type:.point,vertexStart:0,vertexCount:layer==1 ? plan.count/23 : plan.count)
        }
        encoder.endEncoding()
        if let drawable { command.present(drawable) }
        if !wait {
            let revision = generation, slots = self.slots
            let encodedAt = ProcessInfo.processInfo.systemUptime
            if inFlight == 0 { waitingSince = encodedAt }
            inFlight += 1
            command.addCompletedHandler { [weak self] done in
                let finishedAt = ProcessInfo.processInfo.systemUptime
                let gpu = done.gpuEndTime - done.gpuStartTime
                let duration = gpu > 0 ? (encodedAt - start) + gpu : finishedAt - start
                let failed = done.status == .error
                slots.signal()
                DispatchQueue.main.async {
                    guard let self, self.generation == revision else { return }
                    if let pick, !failed,self.sense.serial==bodyRevision {
                        self.sense.map=pick
                        self.picking?(pick)
                    }
                    self.inFlight -= 1
                    self.waitingSince = self.inFlight == 0 ? nil : finishedAt
                    if failed { self.onFailure?() } else { self.record(duration: duration) }
                }
            }
        }
        command.commit()
        if wait {
            command.waitUntilCompleted()
            if let error = command.error { throw error }
            if let pick { sense.map=pick; picking?(pick) }
            record(duration: ProcessInfo.processInfo.systemUptime - start)
        }
    }

    func draw(in view: MTKView) {
        guard canDraw?() == true, slots.wait(timeout: .now()) == .success else { return }
        guard let drawable = view.currentDrawable else { slots.signal(); return }
        do {
            try render(texture: drawable.texture, at: ProcessInfo.processInfo.systemUptime - baseline, drawable: drawable)
        } catch { slots.signal(); onFailure?() }
    }
    func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}

    func export(frames: [MotionFrame], to file: URL, width: Int, height: Int,
                assess: (MotionFrame) throws -> Void) throws {
        guard width >= 64, width <= 2048, height >= 64, height <= 2048, !frames.isEmpty else { throw RenderError("Недопустимый размер видео") }
        let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: width, height: height, mipmapped: false)
        d.usage = [.renderTarget]; d.storageMode = .shared
        guard let texture = hardware.device.makeTexture(descriptor: d) else { throw RenderError("Не удалось создать текстуру") }
        let temporary = file.deletingLastPathComponent().appendingPathComponent(".presence-" + UUID().uuidString)
        guard !FileManager.default.fileExists(atPath: file.path), FileManager.default.createFile(atPath: temporary.path, contents: nil) else {
            throw RenderError("Нужен новый выходной файл")
        }
        defer { try? FileManager.default.removeItem(at: temporary) }
        let output = try FileHandle(forWritingTo: temporary)
        defer { try? output.close() }
        var buffer = Data(count: width * height * 4)
        for (i,frame) in frames.enumerated() {
            try autoreleasepool {
                try assess(frame)
                let t = frame.time ?? Double(i)/25.0
                accept(frame, forget: i == 0)
                yaw = -0.14 + 0.23 * sin(Float(t)*0.46)
                try render(texture: texture, at: t, wait: true)
                buffer.withUnsafeMutableBytes { bytes in
                    texture.getBytes(bytes.baseAddress!, bytesPerRow: width*4,
                                     from: MTLRegionMake2D(0,0,width,height), mipmapLevel: 0)
                }
                try output.write(contentsOf: buffer)
            }
        }
        try output.synchronize()
        try FileManager.default.linkItem(at: temporary, to: file)
    }
}

struct RenderError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

// Обратная связь только от собственных точек. Видеозахват рабочего стола не требуется.
final class ParticleSense {
    private var revision = -1
    private var lastTouch = -100.0
    private var point = SIMD2<Float>.zero
    private var fresh = false
    var map:MTLBuffer?
    var serial:Int { revision }
    func begin(_ next:Int) {
        if next != revision { revision=next; map=nil; fresh=false; lastTouch = -100 }
    }
    func contact(_ p:NSPoint, in box:NSRect) {
        guard box.width>0,box.height>0,box.contains(p) else {return}
        point=SIMD2(Float((p.x-box.minX)*2/box.width-1),Float((p.y-box.minY)*2/box.height-1))
        lastTouch=ProcessInfo.processInfo.systemUptime
        fresh=true
    }
    func pulse()->SIMD4<Float> {
        let age=Float(ProcessInfo.processInfo.systemUptime-lastTouch)
        return SIMD4(point.x,point.y,min(1,age/0.8),age<0.8 ? 1:0)
    }
    func snapshot(holding:Bool, moving:Bool, flat:[Double]?=nil, count:Int=0) -> [String:Any]? {
        var box=flat, n=count
        if let map {
            let cells=map.contents().bindMemory(to:UInt32.self,capacity:128*80)
            var loX=128,hiX=0,loY=80,hiY=0,sx=0,sy=0
            n=0
            for i in 0..<(128*80) where cells[i] != 0 {
                let w=Int(cells[i]),x=i%128,y=i/128
                n+=w; sx+=x*w; sy+=y*w
                loX=min(x,loX); hiX=max(x,hiX); loY=min(y,loY); hiY=max(y,hiY)
            }
            guard n>0 else {return nil}
            box=[Double(loX)/128,Double(loY)/80,Double(hiX+1)/128,Double(hiY+1)/80,
                 (Double(sx)/Double(n)+0.5)/128,(Double(sy)/Double(n)+0.5)/80]
        }
        guard n>0,let box else {return nil}
        defer {fresh=false}
        return ["revision":revision,"count":n,"box":box,"touch":fresh || holding,"moving":moving]
    }
}
