import Cocoa

/// 浮在其他窗口上面的桌面宠物。点击角色打开和教练的对话。
/// 透明像素不接收点击。付款是否解锁只相信本机接口的返回。

final class PetApp: NSObject, NSApplicationDelegate {
    let spritePath: String
    let baseURL: String
    var petWindow: NSPanel?
    var chatWindow: NSPanel?
    var transcript: NSTextView?
    var input: NSTextField?
    var chatOpen = false

    init(spritePath: String, baseURL: String) {
        self.spritePath = spritePath
        self.baseURL = baseURL
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let image = punched(NSImage(contentsOfFile: spritePath) ?? NSImage(size: NSSize(width: 210, height: 210)))
        let size = NSSize(width: 210, height: 210)
        let screen = NSScreen.main?.visibleFrame ?? NSRect(x: 0, y: 0, width: 800, height: 600)
        let frame = NSRect(x: screen.maxX - size.width - 28, y: screen.minY + 36, width: size.width, height: size.height)
        let window = makePanel(frame: frame)
        let view = PetView(frame: NSRect(origin: .zero, size: size))
        view.image = image
        view.imageScaling = .scaleProportionallyUpOrDown
        view.sprite = image
        view.onClick = { [weak self] in self?.toggleChat() }
        window.contentView = view
        window.orderFrontRegardless()
        petWindow = window
    }

    func toggleChat() {
        if chatOpen {
            chatWindow?.orderOut(nil)
            chatOpen = false
            return
        }
        if chatWindow == nil {
            chatWindow = buildChat()
        }
        if let pet = petWindow, let chat = chatWindow {
            var frame = chat.frame
            frame.origin = NSPoint(x: pet.frame.minX - frame.width - 12, y: pet.frame.minY)
            chat.setFrame(frame, display: true)
        }
        chatWindow?.orderFrontRegardless()
        chatOpen = true
    }

    func buildChat() -> NSPanel {
        let frame = NSRect(x: 80, y: 80, width: 320, height: 280)
        let panel = makePanel(frame: frame)
        panel.backgroundColor = NSColor(calibratedRed: 0.07, green: 0.07, blue: 0.06, alpha: 0.96)
        let root = NSView(frame: NSRect(origin: .zero, size: frame.size))
        let title = NSTextField(labelWithString: "时间看板")
        title.frame = NSRect(x: 16, y: 244, width: 200, height: 22)
        title.textColor = NSColor(calibratedWhite: 0.96, alpha: 1)
        title.font = NSFont.systemFont(ofSize: 15, weight: .medium)
        let hint = NSTextField(wrappingLabelWithString: "深度解读要等付款确认。没解锁时，我不会把今天写成一份报告。")
        hint.frame = NSRect(x: 16, y: 204, width: 288, height: 36)
        hint.textColor = NSColor(calibratedWhite: 0.72, alpha: 1)
        hint.font = NSFont.systemFont(ofSize: 12)
        let scroll = NSScrollView(frame: NSRect(x: 16, y: 64, width: 288, height: 132))
        scroll.hasVerticalScroller = true
        scroll.drawsBackground = false
        let text = NSTextView(frame: NSRect(x: 0, y: 0, width: 288, height: 132))
        text.isEditable = false
        text.drawsBackground = false
        text.textColor = NSColor(calibratedWhite: 0.94, alpha: 1)
        text.font = NSFont.systemFont(ofSize: 13)
        text.string = ""
        scroll.documentView = text
        transcript = text
        let field = NSTextField(frame: NSRect(x: 16, y: 18, width: 210, height: 28))
        field.placeholderString = "想问今天的时间"
        field.font = NSFont.systemFont(ofSize: 13)
        field.maximumNumberOfLines = 1
        input = field
        let send = NSButton(title: "发送", target: self, action: #selector(sendChat))
        send.frame = NSRect(x: 234, y: 16, width: 70, height: 30)
        send.bezelStyle = .rounded
        root.addSubview(title)
        root.addSubview(hint)
        root.addSubview(scroll)
        root.addSubview(field)
        root.addSubview(send)
        panel.contentView = root
        return panel
    }

    @objc func sendChat() {
        let raw = (input?.stringValue ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        guard !raw.isEmpty, let url = URL(string: baseURL + "/api/coach") else { return }
        input?.stringValue = ""
        append("你：\(raw)\n")
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try? JSONSerialization.data(withJSONObject: ["message": String(raw.prefix(200))])
        URLSession.shared.dataTask(with: request) { [weak self] data, _, _ in
            let line = Self.replyLine(data)
            DispatchQueue.main.async {
                self?.append(line + "\n")
            }
        }.resume()
    }

    static func replyLine(_ data: Data?) -> String {
        guard let data = data,
              let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return "看板没开着。先在本机跑着时间看板。"
        }
        let generated = object["generated"] as? Bool ?? false
        if generated, let text = object["text"] as? String, !text.isEmpty {
            return text
        }
        if let notice = object["notice"] as? String, !notice.isEmpty {
            return notice
        }
        return "今天的深度解读还没解锁。"
    }

    func append(_ line: String) {
        guard let text = transcript else { return }
        text.string += line
        text.scrollToEndOfDocument(nil)
    }
}

final class PetView: NSImageView {
    var sprite: NSImage?
    var onClick: (() -> Void)?
    private var screenDown = NSPoint.zero
    private var origin = NSPoint.zero
    private var dragging = false

    override func hitTest(_ point: NSPoint) -> NSView? {
        let local = convert(point, from: superview)
        return solid(at: local) ? self : nil
    }

    override func mouseDown(with event: NSEvent) {
        screenDown = NSEvent.mouseLocation
        origin = window?.frame.origin ?? .zero
        dragging = false
    }

    override func mouseDragged(with event: NSEvent) {
        let now = NSEvent.mouseLocation
        let dx = now.x - screenDown.x
        let dy = now.y - screenDown.y
        if abs(dx) + abs(dy) > 3 { dragging = true }
        guard var frame = window?.frame else { return }
        frame.origin = NSPoint(x: origin.x + dx, y: origin.y + dy)
        window?.setFrame(frame, display: true)
    }

    override func mouseUp(with event: NSEvent) {
        if !dragging { onClick?() }
    }

    func solid(at point: NSPoint) -> Bool {
        guard let image = sprite, bounds.width > 0, bounds.height > 0 else { return false }
        if !bounds.contains(point) { return false }
        guard let tiff = image.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff) else { return true }
        let x = Int(point.x / bounds.width * CGFloat(rep.pixelsWide))
        let y = Int((bounds.height - point.y) / bounds.height * CGFloat(rep.pixelsHigh))
        guard let color = rep.colorAt(x: max(0, min(rep.pixelsWide - 1, x)), y: max(0, min(rep.pixelsHigh - 1, y))) else {
            return true
        }
        return color.alphaComponent > 0.15
    }
}

func makePanel(frame: NSRect) -> NSPanel {
    let panel = NSPanel(
        contentRect: frame,
        styleMask: [.borderless, .nonactivatingPanel],
        backing: .buffered,
        defer: false
    )
    panel.level = .floating
    panel.isOpaque = false
    panel.backgroundColor = .clear
    panel.hasShadow = false
    panel.hidesOnDeactivate = false
    panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
    panel.isMovableByWindowBackground = false
    return panel
}

func punched(_ image: NSImage) -> NSImage {
    guard let tiff = image.tiffRepresentation,
          let rep = NSBitmapImageRep(data: tiff),
          let data = rep.bitmapData else { return image }
    let bytes = rep.bitsPerPixel / 8
    if bytes < 4 { return image }
    for y in 0..<rep.pixelsHigh {
        for x in 0..<rep.pixelsWide {
            let i = y * rep.bytesPerRow + x * bytes
            if data[i] < 18 && data[i + 1] < 18 && data[i + 2] < 18 {
                data[i + 3] = 0
            }
        }
    }
    let out = NSImage(size: NSSize(width: rep.pixelsWide, height: rep.pixelsHigh))
    out.addRepresentation(rep)
    return out
}

let arguments = CommandLine.arguments
let sprite = arguments.count > 1 ? arguments[1] : ""
let base = arguments.count > 2 ? arguments[2] : "http://127.0.0.1:8766"
let app = NSApplication.shared
let delegate = PetApp(spritePath: sprite, baseURL: base)
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
