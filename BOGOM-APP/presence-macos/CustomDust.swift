import simd
import AppKit
import Metal

// 65 536 зёрен, каждое содержит два float4, как Grain в Presence.metal.
// Модель не передаёт программу шейдера, путь к файлу или команду для запуска.
final class CustomDust {
    static let count = 65536
    static let stride = 32
    private static var recent: [Int:CustomDust] = [:]
    private static var bundled=[Int:CustomDust]()
    static func presets(_ resources:URL) -> [String:[[Int]]] {
        var result=[String:[[Int]]]()
        for (key,name) in [(-1,"wolf"),(-2,"bird"),(-3,"spider"),(-4,"octopus")] {
            if let data=try? Data(contentsOf:resources.appendingPathComponent(name+".rig")),
               let dust=CustomDust(data),let rig=dust.skeleton {
                bundled[key]=dust
                result[name]=rig.descriptor
            }
        }
        return result
    }
    static func lookup(_ key: Int?) -> CustomDust? { key.flatMap { bundled[$0] ?? recent[$0] } }
    static func store(_ object: CustomDust, id: Int) {
        recent[id] = object
        if recent.count > 3, let first = recent.keys.min() { recent.removeValue(forKey:first) }
    }
    let skeleton:Skeleton?
    let suggestion:String
    private let data: Data
    private var buffers: [UInt64:MTLBuffer] = [:]
    init?(_ data: Data, suggestion:String = "still") {
        self.suggestion = suggestion
        let n=Self.count*Self.stride
        guard data.count>=n else { return nil }
        skeleton = data.count==n ? nil : Skeleton(Data(data.dropFirst(n)))
        if data.count != n && skeleton==nil { return nil }
        let data=Data(data.prefix(n))
        let valid = data.withUnsafeBytes { bytes -> Bool in
            let values = bytes.bindMemory(to: Float.self)
            for i in 0..<Self.count {
                let j = 8*i
                guard abs(values[j]) <= 1.9, abs(values[j+1]) <= 1.5, abs(values[j+2]) <= 1.2,
                    values[j+3] == 2 || values[j+3] == 4,
                    abs(values[j+4]) <= 1, abs(values[j+5]) <= 1, abs(values[j+6]) <= 1,
                    (0...1).contains(values[j+7]) else { return false }
            }
            return true
        }
        guard valid else { return nil }
        self.data = data
    }
    func buffer(_ device: MTLDevice) throws -> MTLBuffer {
        if let old = buffers[device.registryID] { return old }
        guard let new = data.withUnsafeBytes({ p in
            device.makeBuffer(bytes:p.baseAddress!,length:data.count,options:.storageModeShared)
        }) else { throw RenderError("Не хватает памяти для новой формы") }
        buffers[device.registryID] = new
        return new
    }
    func flat(points: Int, angle: Double, pitch:Double = 0, time:Float=0,mode:Behavior = .still,guide:Bool=false,aspect:Float=1.6,motor:VirtualMotor?=nil,point:((CGPoint)->Void)?=nil) -> CGImage? {
        guard let ctx = CGContext(data:nil,width:512,height:512,bitsPerComponent:8,bytesPerRow:2048,
                     space:CGColorSpaceCreateDeviceRGB(), bitmapInfo:CGImageAlphaInfo.premultipliedLast.rawValue)
            else { return nil }
        var pose=skeleton?.solve(time,mode,WalkPath(aspect:aspect))
        if let skeleton,let target=pose,let motor {pose=motor.track(skeleton,target,time)}
        data.withUnsafeBytes { raw in
            let a = raw.bindMemory(to:Float.self)
            for i in 0..<min(Self.count,points) {
                let j = 8*i
                var p=SIMD4<Float>(a[j],a[j+1],a[j+2],1)
                let mark=guide && pose != nil && i%2==0
                if let skeleton, let pose {
                    let ids=skeleton.weights[i]
                    if mark {
                        let joint=pose[(i/2)%pose.count]
                        p=joint.start+(joint.end-joint.start)*a[j+7]
                    } else {
                        let m=pose[Int(ids.x)].transform*p
                        let n=pose[Int(ids.y)].transform*p
                        p=m+(n-m)*(Float(ids.z)/65535)
                    }
                }
                let x = cos(angle)*Double(p.x) + sin(angle)*Double(p.z)
                let depth = -sin(angle)*Double(p.x)+cos(angle)*Double(p.z)
                let y = cos(pitch)*Double(p.y)+sin(pitch)*depth
                let lum = Double(a[j+7])
                let r = 1.2 + 1.9*lum
                ctx.setFillColor(red:0.46+0.35*sin(x*3),green:0.70+0.19*cos(y*3),blue:1,alpha:0.48+0.45*lum)
                if guide { ctx.setFillColor(red:mark ? 1:0.22,green:0.72,blue:mark ? 0.13:1,alpha:mark ? 1:0.24) }
                point?(CGPoint(x:(255+x*155)/512,y:(255+y*155)/512))
                ctx.fillEllipse(in:CGRect(x:255+x*155,y:255+y*155,width:r,height:r))
            }
        }
        return ctx.makeImage()
    }
}
