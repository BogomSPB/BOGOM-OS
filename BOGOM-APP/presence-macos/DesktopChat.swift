import AppKit

struct DeskReply: Decodable {
    let id: Int
    let answer: String?
    let form: String
    let generate, subject, body, program: String?
}

private final class InputPanel: NSPanel {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { false }
    var leave: () -> Void = {}
    override func cancelOperation(_ sender: Any?) { leave() }
}
private final class InputField: NSTextField {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        if event.modifierFlags.intersection(.deviceIndependentFlagsMask) == .command {
            let selectors = ["v":"paste:","c":"copy:","a":"selectAll:","x":"cut:","z":"undo:"]
            if let action = selectors[event.charactersIgnoringModifiers ?? ""] {
                return NSApp.sendAction(NSSelectorFromString(action), to: nil, from: self)
            }
        }
        return super.performKeyEquivalent(with: event)
    }
}
private final class Tap: NSButton {
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
}

final class DesktopChat: NSObject, NSTextFieldDelegate, NSWindowDelegate {
    private let shapeResources: URL
    private let panel = InputPanel(contentRect: .zero, styleMask: [.borderless,.nonactivatingPanel], backing: .buffered, defer: false)
    private let captions = NSWindow(contentRect: .zero, styleMask: .borderless, backing: .buffered, defer: false)
    private let question = NSTextField(labelWithString: ""), response = NSTextField(wrappingLabelWithString: "")
    private let entry = InputField(), send = Tap(), divider = NSView()
    private let status = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    private let cyan = NSColor(srgbRed: 0.39, green: 0.9, blue: 0.95, alpha: 1)
    private let normal = NSWindow.Level(rawValue:Int(CGWindowLevelForKey(.desktopIconWindow))+2)
    private var busy = false, raised = false, counter = 0
    private var history = [[String:String]](), prompt = ""
    private var hide: Timer?
    var refresh: () -> Void = {}
    private(set) var turn: [String:Any]?
    var verified: ((String,String)->Void)?
    var testMode = false

    init(_ resources: URL) {
        shapeResources=resources
        super.init()
        for w in [panel as NSWindow,captions] {
            w.isReleasedWhenClosed = false; w.hasShadow = false; w.isOpaque = false
            w.backgroundColor = .clear; w.level = normal
            w.hidesOnDeactivate = false; w.animationBehavior = .none
            w.collectionBehavior = [.canJoinAllSpaces,.stationary,.ignoresCycle]
            w.isExcludedFromWindowsMenu = true
            w.appearance = NSAppearance(named: .darkAqua)
            w.sharingType = .none
        }
        captions.ignoresMouseEvents = true
        panel.title = "BOGOM CORE"; captions.title = "BOGOM CORE"
        panel.delegate = self; panel.level = normal
        let box = NSView(); box.wantsLayer = true; panel.contentView = box
        box.layer?.cornerRadius = 27; box.layer?.cornerCurve = .continuous
        box.layer?.backgroundColor = NSColor(srgbRed:0.038,green:0.063,blue:0.096,alpha:0.94).cgColor
        box.layer?.borderWidth = 1; box.layer?.borderColor = cyan.withAlphaComponent(0.31).cgColor
        entry.isBordered = false; entry.drawsBackground = false; entry.focusRingType = .none
        entry.isEditable = true; entry.isSelectable = true; entry.usesSingleLineMode = true
        entry.font = .systemFont(ofSize:16); entry.textColor = .white
        entry.placeholderAttributedString = NSAttributedString(string:"Написать ядру…",attributes:[.foregroundColor:NSColor.white.withAlphaComponent(0.57)])
        entry.setAccessibilityLabel("Написать ядру"); entry.delegate = self
        entry.target = self; entry.action = #selector(submit)
        (entry.cell as? NSTextFieldCell)?.sendsActionOnEndEditing = false
        for button in [send] {
            button.isBordered = false; button.title = ""; button.imagePosition = .imageOnly
            button.target = self; button.contentTintColor = cyan; button.focusRingType = .none
        }
        send.action = #selector(submit)
        divider.wantsLayer = true; divider.layer?.backgroundColor = NSColor.white.withAlphaComponent(0.17).cgColor
        for v in [entry,send,divider] as [NSView] { box.addSubview(v) }
        for label in [question,response] {
            label.alignment = .center; label.isEditable = false; label.isSelectable = false
            label.textColor = .white; label.drawsBackground = false
            let shadow = NSShadow(); shadow.shadowBlurRadius = 6; shadow.shadowColor = .black
            label.shadow = shadow
            captions.contentView?.addSubview(label)
        }
        question.lineBreakMode = .byTruncatingTail
        question.font = .systemFont(ofSize:14); question.textColor = NSColor.white.withAlphaComponent(0.71)
        response.font = .systemFont(ofSize:17,weight:.medium)
        response.lineBreakMode = .byWordWrapping
        status.button?.image = NSImage(systemSymbolName:"waveform.circle",accessibilityDescription:"BOGOM CORE")
        status.button?.toolTip = "BOGOM CORE · Вызвать строку или вернуть её на рабочий стол"
        status.button?.target = self; status.button?.action = #selector(toggle)
        panel.leave = { [weak self] in self?.dismiss() }
        DistributedNotificationCenter.default().addObserver(self,selector:#selector(focusNotification(_:)),
            name:Notification.Name("ru.bogom.presence.focus"),object:nil,suspensionBehavior:.deliverImmediately)
        captions.contentView?.wantsLayer = true
        captions.contentView?.layer?.cornerRadius = 19
        captions.contentView?.layer?.backgroundColor = NSColor.black.withAlphaComponent(0.44).cgColor
        controls()
        show("", "Напишите «Стань волком» или «Превратись в птицу»")
        fade(after: 25)
    }
    private func controls() {
        send.image = NSImage(systemSymbolName: busy ? "xmark.circle" : "arrow.up.circle.fill", accessibilityDescription: busy ? "Отмена" : "Отправить")?.withSymbolConfiguration(.init(pointSize:29,weight:.medium))
        send.toolTip = busy ? "Отменить" : "Отправить"
    }
    func layout() {
        guard let screen = NSScreen.screens.first else { return }
        let safe = screen.visibleFrame, width = min(570,safe.width-30)
        let bottom = safe.minY + max(20,min(60,safe.height*0.055))
        panel.setFrame(NSRect(x:round(safe.midX-width/2),y:round(bottom),width:width,height:54),display:true)
        entry.frame = NSRect(x:23,y:16,width:width-93,height:22)
        divider.frame = NSRect(x:width-60,y:17,width:1,height:20)
        send.frame = NSRect(x:width-53,y:5,width:44,height:44)
        panel.level = raised ? .floating : normal
        panel.orderFrontRegardless()
        fit()
    }
    private func fit() {
        guard let screen = NSScreen.screens.first else { return }
        let width = min(660,screen.visibleFrame.width-36)
        let height = max(24,ceil(response.cell?.cellSize(forBounds:NSRect(x:0,y:0,width:width-24,height:1000)).height ?? 24)+4)
        let total = height + (question.stringValue.isEmpty ? 0 : 28) + 24
        captions.setFrame(NSRect(x:round(screen.visibleFrame.midX-width/2),y:panel.frame.maxY+6,width:width,height:total),display:true)
        response.frame = NSRect(x:12,y:12,width:width-24,height:height)
        question.frame = NSRect(x:12,y:height+18,width:width-24,height:20)
        if response.stringValue.isEmpty { captions.orderOut(nil) } else { captions.orderFrontRegardless() }
    }
    private func show(_ user: String, _ answer: String) {
        hide?.invalidate()
        question.stringValue = user; response.stringValue = answer; fit()
    }
    private func fade(after seconds: Double) {
        hide?.invalidate()
        hide = Timer.scheduledTimer(withTimeInterval:seconds,repeats:false) { [weak self] _ in self?.show("","") }
    }
    private func elevate(_ on: Bool) {
        raised = on
        for window in [panel as NSWindow,captions] { window.level = on ? .floating : normal }
        captions.contentView?.wantsLayer = true
        captions.contentView?.layer?.cornerRadius = 19
        captions.contentView?.layer?.backgroundColor = NSColor.black.withAlphaComponent(on ? 0.86 : 0.44).cgColor
        layout()
    }
    @objc private func focusNotification(_ n: Notification) {
        DispatchQueue.main.async { self.focus() }
    }
    @objc private func toggle() {
        if raised { dismiss() } else { focus() }
    }
    private func focus() {
        elevate(true); panel.makeKeyAndOrderFront(nil); panel.makeFirstResponder(entry)
        if !busy && response.stringValue.isEmpty, let last = history.last {
            show(prompt,last["content"] ?? ""); fade(after: 35)
        }
    }
    func windowDidResignKey(_ notification: Notification) {
        if raised { elevate(false) }
    }
    private func dismiss() {
        busy = false; counter += 1; turn = nil
        entry.stringValue = ""; controls(); show("","")
        if raised { elevate(false) }
        panel.resignKey()
    }
    func suspend() {
        dismiss(); history.removeAll(); prompt = ""; panel.orderOut(nil)
    }
    func control(_ control: NSControl, textView: NSTextView, doCommandBy selector: Selector) -> Bool {
        if selector == #selector(NSResponder.cancelOperation(_:)) { dismiss(); return true }
        if selector == #selector(NSResponder.moveUp(_:)) && !busy {
            entry.stringValue = prompt; entry.selectText(nil); return true
        }
        if selector == #selector(NSResponder.insertNewline(_:)) {
            if !busy { submit() }
            return true
        }
        return false
    }
    @objc private func submit() {
        if busy { dismiss(); return }
        let value = entry.stringValue.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !value.isEmpty else { return }
        if value.count>1000 || value.utf8.count>4000 { show("","Сократите сообщение до 1000 знаков."); return }
        entry.stringValue = ""; if !testMode { panel.makeKeyAndOrderFront(nil); panel.makeFirstResponder(entry) }
        ask(value)
    }
    private func ask(_ value: String) {
        turn = nil; counter += 1; prompt = value; busy = true
        controls()
        if ["очисти чат","забудь разговор","очистить чат"].contains(value.lowercased().trimmingCharacters(in:.punctuationCharacters)) {
            history.removeAll(); prompt = ""; finish("История разговора очищена.", save:false); return
        }
        let id = counter
        turn = ["id":id,"text":value]
        waitForReply(id)
    }
    private func waitForReply(_ id: Int) {
        show(prompt,"…"); refresh()
        DispatchQueue.main.asyncAfter(deadline:.now()+7) { [weak self] in
            if self?.counter == id, self?.turn != nil {
                self?.turn = nil; self?.finish("Нет ответа от рабочего стола. Повторите запрос.",save:false)
            }
        }
    }
    func receive(_ reply: DeskReply) {
        guard turn != nil, reply.id == counter else { return }
        turn = nil
        if reply.generate != nil, let program=reply.program {
            let resources=shapeResources
            show(prompt,"Собираю трёхмерную форму из частиц…")
            DispatchQueue.global(qos:.userInitiated).async { [weak self] in
                let dust=TextShape.make(program,resources:resources)
                DispatchQueue.main.async {
                    guard let self, self.counter==reply.id else {return}
                    guard let dust else {
                        self.finish("Не удалось собрать форму. Попробуйте уточнить описание.",save:false)
                        return
                    }
                    CustomDust.store(dust,id:reply.id)
                    self.counter+=1
                    self.turn=["id":self.counter,"text":self.prompt,"ready":reply.id,"behavior":"still"]
                    self.waitForReply(self.counter)
                }
            }
            return
        }
        finish(reply.answer ?? "Пока понимаю команды рабочего стола. Напишите «Помощь».")
    }
    private func finish(_ message: String, save: Bool = true) {
        busy = false; controls(); show(prompt,message)
        if save {
            history += [["role":"user","content":prompt],["role":"assistant","content":message]]
            history = Array(history.suffix(8))
        }
        fade(after:max(30,Double(message.count)*0.18))
        verified?(prompt,message)
    }
    func check(_ text: String) {
        testMode = true
        #if CHECK_DESK
        if let root = panel.contentView, let rep = root.bitmapImageRepForCachingDisplay(in: root.bounds) {
            root.cacheDisplay(in:root.bounds,to:rep)
            let path = URL(fileURLWithPath:CommandLine.arguments[1]).deletingLastPathComponent().appendingPathComponent("bar.png")
            try? rep.representation(using:.png,properties:[:])?.write(to:path)
        }
        print("level",panel.level.rawValue,"input",entry.frame,"editable",entry.isEditable)
        #endif
        entry.stringValue = text
        _ = control(entry,textView:NSTextView(),doCommandBy:#selector(NSResponder.insertNewline(_:)))
    }
}
