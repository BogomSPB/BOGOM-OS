import Foundation
import simd

struct MotorPlan:Codable {
    let session,cloud:Int
    let learn:Bool
    let model:[[Float]]
    var adaptive:[[Float]]?
    var valid:Bool {
        if let adaptive {
            guard adaptive.count==model.count, adaptive.allSatisfy({
                $0.count==3 && (0.38...1.15).contains($0[0]) &&
                (0...0.43).contains($0[1]) && (0...1).contains($0[2])
            }) else {return false}
        }
        return (2...96).contains(model.count) && model.allSatisfy {
            $0.count==2 && (0.38...1.15).contains($0[0]) && (0...0.43).contains($0[1])
        }
    }
}

extension Skeleton {
    var descriptor:[[Int]] {
        bones.map { [$0.parent,$0.role,Int((simd_distance($0.start,$0.end)*1000).rounded())] }
    }
}

// Только виртуальная среда. Контроллер видит углы и смещения после команды.
// Нагрузка зависит от длины звена и всех его потомков.
private struct Plant {
    let response:Float, inertia:Float
    private(set) var previous=SIMD3<Float>.zero
    init(_ load:Float,_ role:Int) {
        let burden=load/(load+0.55)
        response=0.86-0.31*burden-0.045*Float(role%3)
        inertia=0.08+0.19*burden+0.025*Float(role%4)
    }
    mutating func move(_ effort:SIMD3<Float>) -> SIMD3<Float> {
        previous=response*effort+inertia*previous
        return previous
    }
}

final class VirtualMotor {
    typealias Q=simd_quatf
    typealias V=SIMD3<Float>
    private var plan:MotorPlan?
    private var plant=[Plant]()
    private var local=[Q]()
    private var measurements=[[Double]]()
    private var previous=[BonePose]()
    private var frames=0
    private var error=0.0
    // Обратная связь по реально выполненным движениям, отдельно для каждого сустава.
    private var fit=[[Double]]()
    private var changed=0, measured=0
    private var clock:Float?
    func configure(_ input:MotorPlan?) {
        var next = input
        if let value = input {
            guard value.valid else { configure(nil); return }
            if value.learn && value.adaptive == nil {
                next?.adaptive = value.model.map { [$0[0], $0[1], 0] }
            }
        }
        if next?.learn != plan?.learn || next?.session != plan?.session || next?.cloud != plan?.cloud || next?.model.count != plan?.model.count {
            fit=[]; clock=nil; previous=[]; plant=[]; local=[]
            reset(next?.model.count ?? 0)
        }
        plan=next
    }
    private func reset(_ n:Int) {
        measurements=Array(repeating:Array(repeating:0.0,count:5),count:n)
        frames=0; error=0; changed=0; measured=0
    }
    func take() -> [String:Any]? {
        guard let plan,frames>0 else {return nil}
        defer {reset(plan.model.count)}
        return ["session":plan.session,"cloud":plan.cloud,"frames":frames,"error":error/Double(frames*plan.model.count),"rows":measurements,"adjusted":changed,"measured":measured]
    }
    private func record(_ i:Int,_ u:V,_ before:V,_ after:V) {
        measurements[i][0]+=Double(simd_dot(u,u))
        measurements[i][1]+=Double(simd_dot(u,before))
        measurements[i][2]+=Double(simd_dot(before,before))
        measurements[i][3]+=Double(simd_dot(u,after))
        measurements[i][4]+=Double(simd_dot(before,after))
    }
    private func vector(_ q:Q) -> V {
        let length=simd_length(q.imag)
        if length<1e-7 {return .zero}
        return q.imag * ((q.real<0 ? -2:2)*atan2(length,abs(q.real))/length)
    }
    private func turn(_ delta:V) -> Q {
        let a=simd_length(delta)
        return a<1e-7 ? Q(real:1,imag:.zero) : Q(angle:a,axis:delta/a)
    }
    func track(_ rig:Skeleton,_ target:[BonePose],_ t:Float) -> [BonePose] {
        guard let plan,plan.model.count==target.count else {return target}
        if clock==t {return previous}
        defer {clock=t}
        if clock==nil || t<(clock ?? 0) || t-(clock ?? 0)>0.6 {
            fit=Array(repeating:Array(repeating:0.0,count:5),count:target.count)
            var load=rig.bones.enumerated().map {i,b in simd_distance(b.start,b.end)+2*rig.particleLoad[i]}
            for i in (1..<target.count).reversed() {load[rig.bones[i].parent]+=load[i]}
            plant=rig.bones.enumerated().map { Plant(load[$0.offset],$0.element.role) }
            let rotations=target.map {Q($0.transform)}
            local=rig.bones.enumerated().map {i,b in i==0 ? rotations[i] : rotations[b.parent].inverse*rotations[i]}
            previous=target
            return target
        }
        var world=[Q](), result=[BonePose]()
        world.reserveCapacity(target.count); result.reserveCapacity(target.count)
        // Подстраиваем цель ребёнка по уже достигнутой позе родителя в том же кадре.
        for (i,bone) in rig.bones.enumerated() {
            let parent = i==0 ? Q(real:1,imag:V.zero) : world[bone.parent]
            let required=parent.inverse*Q(target[i].transform)
            let residual=vector(required*local[i].inverse)
            let momentum=plant[i].previous
            let model=plan.model[i]
            var u=(residual-model[1]*momentum)/model[0]
            if plan.learn, let priors=plan.adaptive {
                let w=priors[i], row=fit[i]
                let a=row[0], b=row[1], c=row[2], det=a*c-b*b
                var gain=model[0]+w[2]*(w[0]-model[0])
                var drag=model[1]+w[2]*(w[1]-model[1])
                // Первые кадры опираются на перенос. После возбуждения обеих осей
                // используем локальную оценку, не обращаясь к скрытым параметрам Plant.
                if det > max(1e-16,1e-5*a*c) {
                    let g=Float((c*row[3]-b*row[4])/det)
                    let d=Float((a*row[4]-b*row[3])/det)
                    if (0.38...1.15).contains(g) && (0...0.43).contains(d) {
                        gain=g;drag=d;measured+=1
                    }
                } else if a>1e-9 && c<1e-12 {
                    gain=min(1.15,max(0.38,Float(row[3]/a)))
                }
                let candidate=(residual-drag*momentum)/gain
                if simd_length(candidate-u)>1e-7 {changed+=1}
                u=candidate
            }
            u*=min(1,1.35/max(0.00001,simd_length(u)))
            let old=local[i]
            local[i]=simd_normalize(turn(plant[i].move(u))*old)
            let actual=simd_normalize(parent*local[i])
            world.append(actual)
            let start=i==0 ? target[i].start : result[bone.parent].end
            let origin=V(start.x,start.y,start.z)
            let end=SIMD4<Float>(origin+actual.act(bone.end-bone.start),1)
            var matrix=simd_float4x4(actual)
            matrix.columns.3=SIMD4(origin-actual.act(bone.start),1)
            result.append(BonePose(transform:matrix,start:start,end:end))
            if plan.learn {
                let observed=vector(local[i]*old.inverse)
                record(i,u,momentum,observed)
                if plan.adaptive != nil {
                    let values=[simd_dot(u,u),simd_dot(u,momentum),simd_dot(momentum,momentum),
                                simd_dot(u,observed),simd_dot(momentum,observed)]
                    for j in 0..<5 {fit[i][j]=fit[i][j]*0.994+Double(values[j])}
                }
                error+=Double(simd_distance(end,target[i].end))
            }
        }
        if plan.learn {frames+=1}
        previous=result
        return result
    }
}
