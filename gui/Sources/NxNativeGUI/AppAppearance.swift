import AppKit

/// Settings > Appearance: the look of every NxNative window. System follows macOS.
enum AppAppearance: String, CaseIterable, Identifiable {
    case light, dark, system

    static let key = "gui.appearance"

    var id: Self { self }

    var label: String {
        switch self {
        case .light: return "Light"
        case .dark: return "Dark"
        case .system: return "System"
        }
    }

    /// The saved choice; System when nothing valid is saved.
    static var saved: AppAppearance {
        UserDefaults.standard.string(forKey: key).flatMap(AppAppearance.init) ?? .system
    }

    /// Set on the app, not a view, so sheets, menus and open panels follow it too. nil follows macOS.
    @MainActor func apply() {
        switch self {
        case .light: NSApp.appearance = NSAppearance(named: .aqua)
        case .dark: NSApp.appearance = NSAppearance(named: .darkAqua)
        case .system: NSApp.appearance = nil
        }
    }
}
