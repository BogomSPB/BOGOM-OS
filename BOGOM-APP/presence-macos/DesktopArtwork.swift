import AppKit
import QuartzCore

// В плоском режиме один растр дышит за счёт преобразования слоя.
// Неподвижный режим сохраняет тот же рисунок и останавливает таймер.
final class FlatPresenceView: NSView {
    private let art = CALayer()
    private let sky = CAGradientLayer()
    private var timer: Timer?
    private var fps = 0, count = 0
    private var geometry: FormGeometry?
    private var cloud: Int?
    private var form = "", angle: Float = 0
    private var pace = 1.0
    var holding = false
    let motor=VirtualMotor()
    let sense=ParticleSense()
    private var localPoints=[CGPoint]()
    func bodyObservation() -> [String:Any]? {
        guard bounds.width>0,bounds.height>0,let parent=art.superlayer else {return nil}
        var l=1.0,r=0.0,b=1.0,t=0.0,x=0.0,y=0.0,n=0
        for p in localPoints {
            let q=parent.convert(CGPoint(x:p.x*art.bounds.width,y:p.y*art.bounds.height),from:art)
            let u=Double(q.x/bounds.width),v=Double(q.y/bounds.height)
            guard (0...1).contains(u),(0...1).contains(v) else {continue}
            l=min(l,u);r=max(r,u);b=min(b,v);t=max(t,v);x+=u;y+=v;n+=1
        }
        guard n>0 else {return nil}
        return sense.snapshot(holding:holding,moving:false,flat:[l,b,r,t,x/Double(n),y/Double(n)],count:n)
    }
    private var guide=false
    private var manualYaw:Float = 0, manualPitch:Float = 0
    private var mode=Behavior.still, paused=false, clock:Float=0, last:Double?
    private var mask:NSBitmapImageRep?
    func covers(_ point:NSPoint) -> Bool {
        guard let mask, let p=art.superlayer?.convert(point,to:art), art.bounds.contains(p) else {return false}
        let x=Int(p.x/art.bounds.width*512),y=511-Int(p.y/art.bounds.height*512)
        for i in stride(from:max(0,x-10),through:min(511,x+10),by:3) {
            for j in stride(from:max(0,y-10),through:min(511,y+10),by:3) {
                if (mask.colorAt(x:i,y:j)?.alphaComponent ?? 0)>0.05 {return true}
            }
        }
        return false
    }
    func resetView() {manualYaw=0; manualPitch=0; redraw()}
    func orbit(_ x:Float,_ y:Float) {
        manualYaw+=x; manualPitch=min(1.47,max(-1.47,manualPitch+y)); redraw()
    }
    private func redraw() {
        let yaw=Double(angle+manualYaw)
        localPoints.removeAll(keepingCapacity:true)
        let note:(CGPoint)->Void = { self.localPoints.append($0) }
        let image=CustomDust.lookup(cloud)?.flat(points:count,angle:yaw,pitch:Double(manualPitch),time:clock,mode:mode,guide:guide,aspect:Float(bounds.width/max(1,bounds.height)),motor:motor,point:note)
            ?? Self.raster(geometry ?? .resting,points:count,form:form,view:yaw,pitch:Double(manualPitch),time:clock,point:note)
        CATransaction.begin(); CATransaction.setDisableActions(true)
        art.contents=image; mask=image.map { NSBitmapImageRep(cgImage:$0) }
        CATransaction.commit()
    }
    private(set) var frameLoad: Double?
    var canAnimate: (() -> Bool)?

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        sky.colors = [NSColor(srgbRed: 0.030, green: 0.040, blue: 0.079, alpha: 1).cgColor,
                      NSColor(srgbRed: 0.014, green: 0.015, blue: 0.030, alpha: 1).cgColor]
        sky.startPoint = CGPoint(x: 0.35, y: 0.57); sky.endPoint = CGPoint(x: 0.92, y: 0.05)
        sky.type = .radial
        layer?.addSublayer(sky)
        art.contentsGravity = .resizeAspect
        layer?.addSublayer(art)
    }

    required init?(coder: NSCoder) { nil }
    deinit { timer?.invalidate() }

    override func layout() {
        super.layout()
        CATransaction.begin(); CATransaction.setDisableActions(true)
        sky.frame = bounds
        let side = min(bounds.height * 0.67, bounds.width * 0.86)
        art.bounds = CGRect(x: 0, y: 0, width: side, height: side)
        art.position = CGPoint(x: bounds.midX, y: bounds.height * 0.5865)
        CATransaction.commit()
    }

    func show(_ scene: MotionFrame, points: Int, fps nextFPS: Int) {
        let shape = scene.geometry ?? .resting
        let changed=cloud != scene.cloud || form != scene.form
        sense.begin(scene.revision ?? 0)
        motor.configure(scene.motor)
        mode=scene.program; paused=scene.paused == true
        if guide != (scene.guide ?? false) || changed || count != points || geometry != shape || angle != (scene.angle ?? 0) {
            guide=scene.guide ?? false
            if changed {clock=0; last=nil}
            if changed || angle != (scene.angle ?? 0) {manualYaw=0;manualPitch=0}
            form=scene.form; angle=scene.angle ?? 0; cloud=scene.cloud
            count=points;geometry=shape
            redraw()
        }
        pace = Double(scene.pace)
        if fps == nextFPS { return }
        stop(); needsLayout=true
        guard nextFPS > 0 else { return }
        fps = nextFPS
        let pulse = Timer(timeInterval: 1 / Double(fps), repeats: true) { [weak self] _ in self?.tick() }
        pulse.tolerance = 0.01
        RunLoop.main.add(pulse, forMode: .common); timer = pulse
    }

    func stop() {
        guard timer != nil || fps != 0 else { return }
        timer?.invalidate(); timer = nil; fps = 0; frameLoad = nil
        CATransaction.begin(); CATransaction.setDisableActions(true)
        art.setAffineTransform(.identity)
        CATransaction.commit()
    }

    private func tick() {
        guard canAnimate?() == true else { stop(); return }
        let t = ProcessInfo.processInfo.systemUptime
        let dt=min(0.20,t-(last ?? t)); last=t
        if holding || paused {return}
        clock+=Float(dt*pace/0.76)
        let aspect=Float(bounds.width/max(1,bounds.height))
        let pose=Travel.pose(mode,clock,WalkPath(aspect:aspect),aspect,form=="wolf")
        if form=="wolf" || form=="bird" || CustomDust.lookup(cloud)?.skeleton != nil {redraw()}
        let breath=CGFloat(1+0.021*sin(clock))
        CATransaction.begin(); CATransaction.setDisableActions(true)
        if pose.z>0 {
            art.position=CGPoint(x:bounds.midX+CGFloat(pose.x)*bounds.height/2,y:bounds.midY+CGFloat(pose.y)*bounds.height/2)
            let dir:CGFloat = mode == .flight || mode == .hover ? 1 : (cos(pose.w)<0 ? -1 : 1)
            art.setAffineTransform(CGAffineTransform(scaleX:dir*0.68,y:0.68))
        } else {
            art.position=CGPoint(x:bounds.midX,y:bounds.height*0.5865)
            art.setAffineTransform(CGAffineTransform(scaleX:breath,y:breath))
        }
        CATransaction.commit()
        frameLoad = (ProcessInfo.processInfo.systemUptime - t) * Double(fps)
    }

    static func raster(_ g: FormGeometry, points: Int, form: String = "self", view: Double = 0, pitch:Double=0, time:Float=0,point:((CGPoint)->Void)?=nil) -> CGImage? {
        let side = 512
        guard let ctx = CGContext(data: nil, width: side, height: side, bitsPerComponent: 8,
                                  bytesPerRow: side*4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                  bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
        let palette = [(0.23, 0.79, 0.93), (0.42, 0.51, 0.91), (0.64, 0.48, 0.96), (0.94, 0.72, 0.46)]
        var seed: UInt32 = 0x7d361c81
        func noise() -> Double {
            seed = 1664525 &* seed &+ 1013904223
            return Double(seed) / 4294967296
        }
        let fold = Double(g.folds), twist = Double(g.twist), aperture = Double(g.aperture)
        let hue = Double(g.hue), lean = Double(g.lean), tilt = Double(g.tilt)
        let angle = -0.29 + 0.75 * (tilt - 0.5)
        let joints = form=="wolf" ? WolfRig.bones(time,path:WalkPath(aspect:1.6)) : []
        for i in 0..<points {
            let t = noise() * 2 * .pi, family = noise(), v = noise()
            let ridge = (floor(9*v) + 0.42 + 0.18*(9*v).truncatingRemainder(dividingBy: 1))/9
            let a = 2 * .pi * (family < Double(g.filament) ? ridge : v) + twist * (1.60*sin(t + 0.5) + 0.83*sin(2*t - 0.3))
            let wave = (1-fold)*sin(2*t + 0.7) + fold*cos(4*t - 0.55)
            let width = (0.15 + 0.26*(1-aperture))*(1 + 0.42*cos(t)) + 0.055*cos(3*t)
            let rad = 0.50 + 0.24*aperture + 0.12*wave + 0.07*sin(t) + width*cos(a)
            let x = rad*cos(t)*(1.24 - 0.31*Double(g.stretch)) + 0.16*(lean - 0.44)*sin(2*t)
            let y = rad*sin(t)*(0.95 + 0.46*Double(g.stretch)) + 0.14*width*sin(a)
            var px = 256 + 181*(x*cos(angle) - y*sin(angle))
            var py = 256 + 181*(x*sin(angle) + y*cos(angle))
            if form != "self" {
                let side = family < 0.5 ? -1.0 : 1.0
                var u = 0.0, w = 0.0, z = 0.0
                switch form {
                case "wolf":
                    let j=2*((i*313)%512),a=joints[j],b=joints[j+1]
                    let pct=Float(v)
                    let radius=a.w<0 ? -a.w*sqrt(4*pct*(1-pct)) : a.w+(b.w-a.w)*pct
                    let q=a+(b-a)*pct
                    u=Double(q.x)+0.4*Double(radius)*cos(t)
                    w=Double(q.y)-0.83+Double(radius)*sin(t)
                    z=Double(q.z)+Double(radius)*cos(t)
                case "bird":
                    let span = abs(2*family - 1)
                    if v < 0.72 {
                        u = side*1.14*span
                        w = 0.14 + (0.32+0.39*sin(Double(time)*6))*span + 0.16*sin(span*4) - (1-span)*0.46*v/0.72
                        z = -0.5*span + 0.25*cos(t)*(1-span)
                    } else if v < 0.91 {
                        u = 0.17*cos(t)*span; w = 0.26*sin(t)
                        z = sin(t)*0.5+0.12
                    } else {
                        u = side*(0.24*span+0.035*cos(t)); w = -0.12 - 0.56*span; z = -0.82*span
                    }
                case "flower":
                    let r = (0.50 + 0.27*cos(7*t))*(0.62+0.38*v)
                    u = r*cos(t); w = 0.21+r*sin(t); z = 0.30*r
                    if family < 0.18 { u = 0.07*sin(3*v); w = -0.95+1.16*v }
                case "lantern":
                    u = side*(0.40+0.075*cos(t)); w = v*1.1-0.60
                    if family < 0.30 { u = 0.52*cos(t); w = v<0.5 ? -0.62 : 0.84-abs(u)*0.62 }
                    if family > 0.70 { u = 0.15*sin(t)*v; w = v*0.68-0.42 }
                    z = 0.38*sin(t)
                default:
                    let a = 15*v, r = 0.06+0.85*v+0.08*sin(t)
                    u = r*cos(a); w = r*sin(a); z = 0.36*cos(t)
                }
                let depth = z*cos(view)-u*sin(view)
                let size:Double=form=="wolf" ? 137 : 178
                px = 256 + size*(u*cos(view)+z*sin(view))
                py = 256 + size*(w*cos(pitch)+depth*sin(pitch))
            } else if view != 0 || pitch != 0 {
                let x0=px-256,y0=py-256,z0=33*sin(a)
                px=256+x0*cos(view)+z0*sin(view)
                py=256+y0*cos(pitch)+(z0*cos(view)-x0*sin(view))*sin(pitch)
            }
            let light = noise(), grain = 0.75 + 2.5 * pow(light, 3)
            let band = (sin(t + hue*2 + 0.4*cos(a)) + 1) * 1.47
            let c = palette[light > 0.969 ? 3 : min(2, Int(band))]
            ctx.setFillColor(red: c.0, green: c.1, blue: c.2, alpha: 0.35 + 0.62*light)
            point?(CGPoint(x:px/512,y:py/512))
            ctx.fillEllipse(in: CGRect(x: px, y: py, width: grain, height: grain))
        }
        return ctx.makeImage()
    }
}

// Неподвижные буквы задают маску. Свет проходит по ней коротко и только по разрешению CORE.
final class DesktopSignature: NSView {
    private let base = CATextLayer(), maskText = CATextLayer()
    private let light = CALayer(), streak = CAGradientLayer()
    private var timer: Timer?, enabled = false, previous = -Double.infinity
    private var title = ""
    private let font = NSFont.systemFont(ofSize: 11, weight: .semibold)
    var permitted: (() -> Bool)?

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        for text in [base, maskText] {
            text.alignmentMode = .left
            text.truncationMode = .none
        }
        layer?.addSublayer(base)
        layer?.addSublayer(light); light.mask = maskText
        light.addSublayer(streak); streak.isHidden = true
        streak.colors = [NSColor.clear.cgColor, NSColor.cyan.withAlphaComponent(0.28).cgColor,
                         NSColor(srgbRed: 0.62, green: 0.94, blue: 1, alpha: 1).cgColor, NSColor.white.cgColor,
                         NSColor(srgbRed: 1, green: 0.76, blue: 0.5, alpha: 1).cgColor,
                         NSColor(srgbRed: 0.68, green: 0.60, blue: 1, alpha: 0.47).cgColor, NSColor.clear.cgColor]
        streak.locations = [0, 0.20, 0.40, 0.49, 0.56, 0.71, 1]
        streak.startPoint = CGPoint(x: 0, y: 0.15); streak.endPoint = CGPoint(x: 1, y: 0.85)
        setAccessibilityElement(true); setAccessibilityRole(.staticText)
    }
    required init?(coder: NSCoder) { nil }
    deinit { timer?.invalidate() }
    override func viewDidChangeBackingProperties() {
        super.viewDidChangeBackingProperties()
        for text in [base, maskText] { text.contentsScale = window?.backingScaleFactor ?? 1 }
    }
    func show(_ value: String, glint: Bool) {
        if value != title {
            title = value
            CATransaction.begin(); CATransaction.setDisableActions(true)
            let baseColor = NSColor(srgbRed: 0.77, green: 0.82, blue: 0.89, alpha: 0.76)
            for (text, color) in [(base, baseColor), (maskText, NSColor.white)] {
                text.string = NSAttributedString(string: value, attributes: [.font: font, .kern: 1.15, .foregroundColor: color])
                text.contentsScale = window?.backingScaleFactor ?? 1
            }
            let width = (base.string as? NSAttributedString)?.size().width ?? 120
            setFrameSize(NSSize(width: ceil(width) + 2, height: 17))
            setAccessibilityLabel(value)
            needsLayout = true
            CATransaction.commit()
        }
        if enabled == glint { return }
        enabled = glint
        timer?.invalidate(); timer = nil
        CATransaction.begin(); CATransaction.setDisableActions(true)
        streak.removeAllAnimations(); streak.isHidden = true
        CATransaction.commit()
        guard glint else { return }
        sweep()
        let pulse = Timer(timeInterval: 16, repeats: true) { [weak self] _ in self?.sweep() }
        pulse.tolerance = 2; RunLoop.main.add(pulse, forMode: .common); timer = pulse
    }
    func stopGlint() { if enabled { show(title, glint: false) } }
    override func layout() {
        super.layout()
        CATransaction.begin(); CATransaction.setDisableActions(true)
        base.frame = bounds; light.frame = bounds; maskText.frame = bounds
        let width = max(12, bounds.width * 0.42)
        streak.bounds = CGRect(x: 0, y: 0, width: width, height: bounds.height)
        streak.position = CGPoint(x: -width, y: bounds.height * 0.5865)
        CATransaction.commit()
    }
    private func sweep() {
        let now = ProcessInfo.processInfo.systemUptime
        guard enabled, permitted?() == true, now - previous >= 12 else { return }
        layoutSubtreeIfNeeded(); previous = now
        let pass = CABasicAnimation(keyPath: "position.x")
        pass.fromValue = -streak.bounds.width; pass.toValue = bounds.width + streak.bounds.width
        pass.duration = 1.65; pass.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
        CATransaction.begin(); CATransaction.setDisableActions(true)
        streak.isHidden = false; streak.add(pass, forKey: "sweep")
        CATransaction.commit()
    }
}
