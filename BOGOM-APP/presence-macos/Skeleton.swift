import Foundation
import simd
import Metal

struct Joint {
    let parent, role:Int
    let phase, amplitude, frequency: Float
    let start, end:SIMD3<Float>
}
struct BonePose {
    let transform:simd_float4x4
    let start,end:SIMD4<Float>
}
final class Skeleton {
    typealias V = SIMD3<Float>
    typealias Q = simd_quatf
    static let skinBytes=65536*8
    let weights:[SIMD4<UInt16>]
    let bones:[Joint]
    let particleLoad:[Float]
    let stride:Float
    let floorY:Float
    private var buffers=[UInt64:MTLBuffer]()
    init?(_ bytes:Data) {
        let n=bytes.count-Self.skinBytes
        guard n>=96, n<=96*48, n%48==0 else {return nil}
        let count=n/48
        let pairs=bytes.prefix(Self.skinBytes).withUnsafeBytes { Array($0.bindMemory(to:SIMD4<UInt16>.self)) }
        guard pairs.count==65536, pairs.allSatisfy({Int($0.x)<count && Int($0.y)<count && $0.z<=32768 && $0.w==0}) else {return nil}
        let values=bytes.suffix(n).withUnsafeBytes { Array($0.bindMemory(to:Float.self)) }
        guard values.allSatisfy({$0.isFinite && abs($0)<=100}) else {return nil}
        var items=[Joint](), steps=[Float](), feet=[Float]()
        for k in 0..<count {
            let i=k*12
            let parent=Int(values[i]), role=Int(values[i+1])
            let start=V(values[i+4],values[i+5],values[i+6])
            let end=V(values[i+8],values[i+9],values[i+10])
            guard (k==0 ? parent == -1 && role == 0 : parent>=0 && parent<k && (0...14).contains(role)),
                  values[i]==Float(parent),values[i+1]==Float(role),abs(values[i+3])<=1.5,
                  (0...16).contains(values[i+7]),simd_length(start)<2.6,simd_length(end)<2.6,
                  k==0 || simd_distance(start,items[parent].end)<0.001 else {return nil}
            items.append(Joint(parent:parent,role:role,phase:values[i+2],amplitude:values[i+3],
                               frequency:values[i+7],start:start,end:end))
            if role==6, parent>=0, items[parent].role==5 {
                let root=items[parent].parent
                if root>=0 && items[root].role==4 {
                    feet.append(end.y)
                    steps.append(simd_distance(items[root].start,end))
                }
            }
        }
        // Масса сегмента складывается из долей всех связанных с ним частиц.
        var mass=[Float](repeating:0,count:count)
        for link in pairs {
            let w=Float(link.z)/65535
            mass[Int(link.x)]+=1-w
            mass[Int(link.y)]+=w
        }
        particleLoad=mass.map { $0/65536 }
        weights=pairs; bones=items
        stride=steps.isEmpty ? 0.72 : min(1.38,max(0.42,steps.sorted()[steps.count/2]*1.05))
        floorY=min(-0.25, feet.min() ?? -0.75)
    }
    func buffer(_ device:MTLDevice) throws -> MTLBuffer {
        if let old=buffers[device.registryID] {return old}
        guard let b=weights.withUnsafeBytes({device.makeBuffer(bytes:$0.baseAddress!,length:$0.count,options:.storageModeShared)}) else {
            throw RenderError("Не хватает памяти для привязок скелета")
        }
        buffers[device.registryID]=b
        return b
    }
    func travel(_ t:Float,path:WalkPath)->SIMD4<Float> {
        var pose=path.travel(t*stride/1.43)
        pose.y+=(-0.83-floorY)*pose.z
        return pose
    }
    // Зафиксировать цель в мировых координатах на фазе опоры, затем перенести к следующей опоре.
    private func target(_ foot:Joint,_ t:Float,_ path:WalkPath) -> V {
        let p=t+foot.phase/(2*Float.pi), phase=p-floor(p)
        let s=t*stride, base=SIMD2<Float>(foot.end.x,foot.end.z)
        let center=s+(0.31-phase)*stride
        let a=path.world(base,center),b=path.world(base,center+stride)
        let u=max(0,(phase-0.62)/0.38)
        let pose=path.pose(s)
        let q=WalkPath.rotate(a+(b-a)*u*u*(3-2*u)-SIMD2<Float>(pose.x,pose.y),-pose.z)
        let lift=sin(u*Float.pi)
        return V(q.x,foot.end.y+0.20*stride*lift*lift,q.y)
    }
    private func knee(_ root:V,_ goal:V,_ first:Joint,_ second:Joint) -> V {
        let l1=simd_distance(first.start,first.end),l2=simd_distance(second.start,second.end)
        let v=goal-root, length=max(0.0001,simd_length(v))
        let axis=v/length, d=min(l1+l2,max(abs(l1-l2)+0.0001,length))
        let along=(d*d+l1*l1-l2*l2)/(2*d)
        let h=sqrt(max(0,l1*l1-along*along))
        var bend=first.end-(first.start+second.end)*0.5
        bend.z += 0.058*cos(first.phase)
        bend.x += first.start.x>0 ? -0.063:0.063
        bend-=axis*simd_dot(axis,bend)
        if simd_length(bend)<0.001 { bend=simd_cross(axis,V(1,0,0)) }
        return root+axis*along+bend/max(0.001,simd_length(bend))*h
    }
    func solve(_ t:Float,_ mode:Behavior,_ path:WalkPath) -> [BonePose] {
        let x=V(1,0,0),y=V(0,1,0),z=V(0,0,1)
        let identity=Q(angle:0,axis:z)
        var rotations=[Q](), result=[BonePose]()
        result.reserveCapacity(bones.count); rotations.reserveCapacity(bones.count)
        var targets=[Int:V]()
        for (i,b) in bones.enumerated() {
            let arg=t*b.frequency+b.phase, wave=sin(arg), a=b.amplitude
            let start:V
            var rotation:Q
            if i==0 {
                var lift=a*sin(arg)
                if mode == .walk {lift = -0.061*stride + 0.011*cos(t*4*Float.pi)}
                if mode == .flight {lift = -0.051*sin(8.6*t)}
                start=b.start+V(0,lift,0)
                rotation=Q(angle:0.015*sin(t*1.52),axis:z)
            } else {
                let p=result[b.parent].end
                start=V(p.x,p.y,p.z)
                rotation=rotations[b.parent]
            }
            var local=identity
            if mode == .walk && b.role==4 && i+2<bones.count && bones[i+1].parent==i &&
                bones[i+2].parent==i+1 && bones[i+1].role==5 && bones[i+2].role==6 {
                let foot=bones[i+2]
                let goal=target(foot,t,path)-(foot.end-foot.start)
                targets[i]=knee(start,goal,b,bones[i+1])
                targets[i+1]=goal
                targets[i+2]=start+(foot.end-foot.start)
            }
            if let goal=targets[i] {
                let v=b.end-b.start, w=goal-start
                if b.role==6 { rotation=identity }
                else if simd_length(v)>0.0001 && simd_length(w)>0.0001 {rotation=Q(from:simd_normalize(v),to:simd_normalize(w))}
            } else {
                switch b.role {
                case 0: local=Q(angle:a*wave,axis:z)
                case 1,9: local=Q(angle:a*wave,axis:y)*Q(angle:a*0.49*cos(arg),axis:z)
                case 2,3: local=Q(angle:a*wave,axis:z)*Q(angle:1.15*a*cos(arg),axis:y)
                case 4,5,6:
                    let f:Float=mode == .hop ? max(0,-sin(6.28*t)) : wave
                    local=Q(angle:a*f*(b.role==5 ? -1 : 0.72),axis:z)
                case 7,8:
                    let gain:Float=0.56+0.44*sin(1.53*t)
                    local=Q(angle:a*(wave*gain+0.13),axis:y)*Q(angle:0.16*a*cos(arg),axis:z)
                case 10: local=Q(angle:a*wave,axis:x)*Q(angle:a*cos(arg),axis:y)
                case 11: local=Q(angle:a*wave,axis:z)*Q(angle:a*cos(arg),axis:x)
                case 12: local=Q(angle:a*wave,axis:z)*Q(angle:0.48*a*cos(arg),axis:x)
                case 13,14: local=Q(angle:a*wave,axis:z)*Q(angle:0.7*a*sin(0.61*arg),axis:x)
                default:break
                }
                rotation=simd_normalize(rotation*local)
            }
            var matrix=simd_float4x4(rotation)
            matrix.columns.3=SIMD4<Float>(start-rotation.act(b.start),1)
            let end=start+rotation.act(b.end-b.start)
            result.append(BonePose(transform:matrix,start:SIMD4(start,1),end:SIMD4(end,1)))
            rotations.append(rotation)
        }
        return result
    }
}
