// SPDX-License-Identifier: AGPL-3.0-only
// Вызов штатного мотора без окна и рендера Metal.
import Foundation
import simd

struct RenderError: Error {
    let message: String
    init(_ text: String) { message = text }
}

let bytes = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1]))
guard let rig = Skeleton(Data(bytes.dropFirst(65536 * 32))) else {
    throw RenderError("Invalid rig")
}
let mode = Behavior.parse(CommandLine.arguments[2])
let path = WalkPath(aspect: 1.6)
let encoder = JSONEncoder()
print(String(decoding: try encoder.encode(rig.descriptor), as: UTF8.self))
fflush(stdout)

struct Trial: Decodable {
    let plan: MotorPlan
    let offset: Int
    let record: Bool
}

func joints(_ pose: [BonePose]) -> [[Int]] {
    pose.map { bone in
        [bone.end.x, bone.end.y, bone.end.z].map { Int(($0 * 10000).rounded()) }
    }
}

while let line = readLine() {
    let trial = try JSONDecoder().decode(Trial.self, from: Data(line.utf8))
    guard trial.plan.valid, trial.plan.model.count == rig.bones.count else {
        throw RenderError("Invalid plan")
    }
    // Каждый замер начинается с одной и той же исходной позы и нулевой инерции.
    let motor = VirtualMotor()
    motor.configure(trial.plan)
    var samples: [[[[Int]]]] = []
    for i in 0...120 {
        let t = Float(trial.offset + i) / 60
        let target = rig.solve(t, mode, path)
        let actual = motor.track(rig, target, t)
        if trial.record && i % 3 == 0 { samples.append([joints(target), joints(actual)]) }
    }
    guard var result = motor.take() else { throw RenderError("Missing measurements") }
    result["samples"] = samples
    print(String(decoding: try JSONSerialization.data(withJSONObject: result), as: UTF8.self))
    fflush(stdout)
}
