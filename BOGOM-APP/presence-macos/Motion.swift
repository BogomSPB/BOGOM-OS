import Foundation
import simd

enum Behavior: Int {
    case still, walk, flight, glide, swim, sail, drive, hover, sway, hop, crawl
    static let names = ["still","walk","flight","glide","swim","sail","drive","hover","sway","hop","crawl"]
    static func parse(_ name: String?) -> Behavior {
        Behavior(rawValue: names.firstIndex(of:name ?? "") ?? 0) ?? .still
    }
}

// Локальные единицы модели. Путь состоит из двух прямых и двух плавных разворотов.
struct WalkPath {
    let half: Float
    let radius: Float = 0.86
    let scale: Float
    init(aspect: Float) {
        scale = min(0.318, aspect * 0.264)
        half = max(0.28,aspect/scale-2.95)
    }
    func pose(_ distance: Float) -> SIMD3<Float> {
        let arc = Float.pi*radius, straight = 2*half
        let cycle = 2*(arc+straight)
        var s = (distance+half).truncatingRemainder(dividingBy:cycle)
        if s < 0 { s += cycle }
        if s < straight { return .init(s-half,-radius,0) }
        s -= straight
        if s < arc {
            let a = s/radius
            return .init(half+radius*sin(a),-radius*cos(a),a)
        }
        s -= arc
        if s < straight { return .init(half-s,radius,.pi) }
        let a = (s-straight)/radius
        return .init(-half-radius*sin(a),radius*cos(a),Float.pi+a)
    }
    static func rotate(_ p: SIMD2<Float>, _ a: Float) -> SIMD2<Float> {
        .init(p.x*cos(a)-p.y*sin(a),p.x*sin(a)+p.y*cos(a))
    }
    func world(_ foot: SIMD2<Float>, _ s:Float) -> SIMD2<Float> {
        let pos=pose(s)
        return SIMD2<Float>(pos.x,pos.y)+Self.rotate(foot,pos.z)
    }
    // Фиксируем каждую опорную лапу в мировой точке середины шага.
    // На переносе поднимаем её по дуге, включая поворот корпуса у края.
    func foot(_ time:Float, _ index:Int) -> SIMD3<Float> {
        let step:Float = 1.43, contact:Float = 0.63
        let offset:[Float] = [0,0.5,0.25,0.75]
        let u = time+offset[index], phase = u-floor(u)
        let base=SIMD2<Float>(index<2 ? -0.61 : 0.64,index%2==0 ? 0.135 : -0.135)
        let s = time*step
        let center = s+(contact*0.5-phase)*step
        let a = world(base,center)
        let f = max(0,(phase-contact)/(1-contact))
        let w = a+(world(base,center+step)-a)*(f*f*(3-2*f))
        let body=pose(s)
        let local=Self.rotate(w-SIMD2<Float>(body.x,body.y),-body.z)
        let lift = sin(.pi*f)
        return .init(local.x,0.057+0.168*lift*lift,local.y)
    }
    func travel(_ time: Float) -> SIMD4<Float> {
        let p=pose(time*1.43)
        return .init(p.x*scale,-0.38+scale*(0.83-0.123*p.y),scale,p.z)
    }
}

struct WolfRig {
    typealias V = SIMD3<Float>
    // В каждой паре float4 хранятся концы объёмного сегмента и радиусы.
    // Отрицательный первый радиус обозначает эллипсоид.
    static func bones(_ t:Float, path:WalkPath) -> [SIMD4<Float>] {
        var groups = [(SIMD4<Float>,SIMD4<Float>,Int)]()
        func bone(_ a:V,_ b:V,_ r:Float,_ s:Float,_ weight:Int) {
            groups.append((SIMD4(a,r),SIMD4(b,s),weight))
        }
        func oval(_ a:V,_ b:V,_ r:Float,_ depth:Float,_ weight:Int) { bone(a,b,-r,depth,weight) }
        let cycle = 2*Float.pi*t
        let up:Float = 0.021*cos(2*cycle+0.7)
        let breathing:Float = 0.008*sin(t*3)
        let shoulder:Float=1.02+up
        let hip:Float=0.98-up*0.6
        let skull:Float=1.36+up*0.5+0.023*sin(cycle+0.4)
        let snout:Float=skull-0.084+0.024*sin(cycle-0.8)
        // Спина, бока, грудь, круп, воротник и загривок.
        oval(V(-0.88,hip,0),V(0.82,shoulder,0),0.244+breathing,0.191,23)
        oval(V(-0.31,0.99+up,0),V(0.80,0.94+up,0),0.302,0.214,16)
        oval(V(-0.82,hip-0.13,0),V(-0.22,hip+0.08,0),0.245,0.198,10)
        oval(V(0.28,0.85+up,0),V(0.88,skull+0.14,0),0.248,0.219,12)
        bone(V(0.35,shoulder+0.075,0),V(0.95,skull-0.025,0),0.256,0.157,10)
        bone(V(0.40,shoulder+0.23,0),V(0.88,skull+0.07,0),0.086,0.107,6)
        bone(V(0.74,shoulder+0.11,0),V(0.67,shoulder-0.36,0),0.163,0.019,5)
        // Череп, сужающаяся морда, нос, челюсть, уши, щёки и глаза.
        oval(V(0.71,skull,0),V(1.195,skull,0),0.190,0.162,14)
        bone(V(1.038,skull-0.022,0),V(1.381,snout,0),0.123,0.059,8)
        oval(V(1.31,snout+0.021,0),V(1.428,snout+0.019,0),0.049,0.064,3)
        bone(V(0.984,skull-0.12,0),V(1.322,snout-0.095,0),0.072,0.023,4)
        for side:Float in [-1,1] {
            bone(V(0.912,skull+0.094,side*0.094),V(0.828+side*0.05,skull+0.353,side*0.154),0.095,0.005,5)
            bone(V(0.96,skull-0.031,side*0.095),V(0.698,skull-0.19,side*0.226),0.104,0.005,4)
            oval(V(1.043,skull+0.028,side*0.147),V(1.11,skull+0.036,side*0.123),0.017,0.015,1)
        }
        var tail=V(-0.676,hip+0.055,0)
        let widths:[Float]=[0.094,0.123,0.142,0.114,0.074,0.006]
        for j in 1...5 {
            let q=Float(j)*0.20
            let end=V(-0.676-0.933*q,hip+0.055-0.594*q+0.094*sin(q*6.28)+q*0.086*sin(t*3-2*q),0.164*q*sin(cycle-2*q))
            bone(tail,end,widths[j-1],widths[j],4)
            tail=end
        }
        for i in 0..<4 {
            let rear=i<2, side:Float=i%2==0 ? 1 : -1
            let root=V(rear ? -0.555 : 0.522,rear ? hip : shoulder,side*0.137)
            let paw=path.foot(t,i)
            let ankle=paw+V(rear ? -0.104 : -0.054,rear ? 0.232 : 0.102,0)
            let delta=ankle-root
            let length=simd_length(delta)
            let reach:Float=rear ? 0.464 : 0.505
            let bend=sqrt(max(0.002,reach*reach-length*length*0.25))
            let axis=simd_normalize(V(-delta.y,delta.x,0))
            let joint=(root+ankle)*0.5+axis*bend*(rear ? 1 : -1)
            oval(root+V(0,0.186,0),joint-V(0,0.074,0),rear ? 0.16 : 0.119,0.096,8)
            bone(root,joint,rear ? 0.176 : 0.117,0.072,6)
            bone(joint,ankle,0.083,0.04,6)
            bone(ankle,paw,0.044,0.042,3)
            oval(paw-V(0.061,0,0),paw+V(0.152,0,0),0.056,0.059,4)
        }
        let sum = groups.reduce(0){ $0+$1.2 }
        var result = [SIMD4<Float>]()
        result.reserveCapacity(1024)
        var cursor=0
        for (start,end,weight) in groups {
            cursor += weight
            while result.count < 2*(cursor*512/sum) { result.append(start); result.append(end) }
        }
        return result
    }
}

struct Travel {
    static func pose(_ mode:Behavior,_ t:Float,_ path:WalkPath,_ aspect:Float,_ wolf:Bool) -> SIMD4<Float> {
        if wolf {return path.travel(t)}
        let scale=min(0.315,aspect*0.30)
        let span=max(0.05,aspect-1.95*scale)
        let a=t*0.82
        switch mode {
        case .flight,.glide:
            let height:Float=0.315+0.155*sin(2*a-0.9)+0.048*sin(3*a)
            return .init(span*sin(a),height,scale*(0.91+0.085*cos(a)),atan2(cos(a),0.57*sin(a)))
        case .swim,.sail,.drive,.walk,.hop,.crawl:
            let rate:Float=mode == .drive ? 0.59 : mode == .walk ? 0.41 : 0.47
            let phase=t*rate
            var y:Float = -0.054
            if mode == .swim { y += 0.119*sin(phase*3.0) }
            if mode == .sail { y += 0.028*sin(3*t) }
            if mode == .walk { y += 0.014*cos(4*Float.pi*t) }
            if mode == .hop { y += 0.225*max(0,sin(6.28*t)) }
            return .init(span*sin(phase),y,scale*0.92,atan2(0.2*sin(phase),cos(phase)))
        case .hover:
            return .init(span*0.48*sin(t*0.69),0.23+0.098*sin(1.76*t),scale,0)
        default:return .zero
        }
    }
}
