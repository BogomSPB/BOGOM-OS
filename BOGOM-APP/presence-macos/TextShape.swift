import Foundation

// Получаем только проверяемое облако от локального генератора, вне главного потока.
enum TextShape {
    static func make(_ program:String, resources:URL) -> CustomDust? {
        guard program.utf8.count <= 20000 else { return nil }
        let proc=Process(), input=Pipe(), output=Pipe()
        let pinned=FileManager.default.homeDirectoryForCurrentUser
            .appendingPathComponent("Library/Application Support/BOGOM/CORE-v2/software/runtime/bin/python")
        proc.executableURL=FileManager.default.isExecutableFile(atPath:pinned.path) ? pinned : URL(fileURLWithPath:"/usr/bin/python3")
        proc.arguments=["-E","-s","-B",resources.appendingPathComponent("src/BOGOM-CORE/v2/solids.py").path]
        proc.standardInput=input;proc.standardOutput=output;proc.standardError=FileHandle.nullDevice
        do {
            try proc.run()
            DispatchQueue.global().asyncAfter(deadline:.now()+5) {
                if proc.isRunning { proc.terminate() }
            }
            try input.fileHandleForWriting.write(contentsOf:Data(program.utf8))
            try input.fileHandleForWriting.close()
            let data=output.fileHandleForReading.readDataToEndOfFile()
            proc.waitUntilExit()
            guard proc.terminationStatus==0,data.count==CustomDust.count*CustomDust.stride else {return nil}
            return CustomDust(data)
        } catch {
            if proc.isRunning {proc.terminate()}
            return nil
        }
    }
}
