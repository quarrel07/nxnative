import Foundation

/// Schema 1 representation of `Contents/Resources/dm/launcher.json`.
/// Follows `docs/launcher.schema.json` and `docs/frontends.md` ("The settings list").
public struct LauncherSettingsFile: Decodable, Sendable, Equatable {
    public let schema: Int?
    public let game: String
    public let settings: [LauncherSetting]

    public var effectiveSchema: Int { schema ?? 1 }

    public init(schema: Int? = 1, game: String, settings: [LauncherSetting]) {
        self.schema = schema
        self.game = game
        self.settings = settings
    }

    public static func load(from url: URL) throws -> LauncherSettingsFile {
        let data = try Data(contentsOf: url)
        return try JSONDecoder().decode(LauncherSettingsFile.self, from: data)
    }
}

public struct LauncherSetting: Decodable, Identifiable, Sendable, Equatable {
    public struct BaseSize: Decodable, Sendable, Equatable {
        public let docked: [Int]
        public let handheld: [Int]

        public init(docked: [Int], handheld: [Int]) {
            self.docked = docked
            self.handheld = handheld
        }
    }

    public let env: String
    public let kind: String
    public let label: String
    public let note: String
    public let defaultValue: String
    public let section: String?
    public let needs: String?
    /// `[[<needs>, <note>], ...]`: the row is drawn but shown off (grayed) with the note while one of these fails, as it would do nothing then.
    public var limits: [[String]]? = nil
    /// `{"<value>": [<needs>, <note>]}`: a choice listed but grayed, with the note, while its needs fails (120 fps without Variable frame rate where the build has no 120 Hz step).
    public var optionLimits: [String: [String]]? = nil
    public let level: String?
    public let base: BaseSize?
    public let options: [[String]]?
    public let min: Double?
    public let max: Double?
    public let step: Double?
    public let on: String?
    public let off: String?

    public var id: String { env }
    public var sectionTitle: String { section ?? "Game" }
    public var isBasic: Bool { level == "basic" }
    public var onValue: String { on ?? "1" }
    public var offValue: String { off ?? "0" }

    public var choiceOptions: [(value: String, label: String)] {
        (options ?? []).compactMap { pair in
            guard pair.count >= 2 else { return nil }
            return (pair[0], pair[1])
        }
    }

    public var rangeSpec: (bounds: ClosedRange<Double>, step: Double)? {
        guard kind == "range",
              let lo = min, let hi = max,
              lo.isFinite, hi.isFinite, lo <= hi else { return nil }
        let st = step ?? 0.05
        guard st.isFinite, st > 0 else { return nil }
        return (lo...hi, st)
    }

    public func isDefault(_ value: String) -> Bool {
        if kind == "range" {
            guard let lhs = Double(value), let rhs = Double(defaultValue) else { return value == defaultValue }
            return abs(lhs - rhs) < 1e-6
        }
        return value == defaultValue
    }

    public func validRangeValue(_ value: String) -> Double? {
        guard let spec = rangeSpec,
              !value.contains(where: { $0 == "x" || $0 == "X" }),
              let number = Double(value),
              number.isFinite,
              spec.bounds.contains(number) else { return nil }
        return number
    }

    public func accepts(_ value: String) -> Bool {
        switch kind {
        case "choice":
            return choiceOptions.contains { $0.value == value }
        case "range":
            return validRangeValue(value) != nil
        case "toggle":
            return value == onValue || value == offValue
        default:
            return true
        }
    }

    /// Evaluates a `needs` dependency: parts joined by `&`, each `<VAR>=<value>` (`<VAR>=<a>|<b>` for any of several values) or `<VAR>><number>` (a range above it).
    /// A part naming a variable not present in the game's settings holds.
    public static func needsHold(_ needs: String, given values: [String: String]) -> Bool {
        needs.split(separator: "&").allSatisfy { part in
            if let eq = part.firstIndex(of: "=") {
                guard let current = values[String(part[..<eq])] else { return true }
                return part[part.index(after: eq)...].split(separator: "|", omittingEmptySubsequences: false).contains { $0 == current }
            }
            if let gt = part.firstIndex(of: ">") {
                guard let current = values[String(part[..<gt])] else { return true }
                guard let v = Double(current), let floor = Double(part[part.index(after: gt)...]) else { return false }
                return v > floor + 1e-9
            }
            return true
        }
    }

    /// The note of the first limit that fails with these values: the row is shown off with it. nil: the row works.
    public func limitNote(given values: [String: String]) -> String? {
        limits?.first { $0.count == 2 && !Self.needsHold($0[0], given: values) }?[1]
    }

    /// The notes of the choices that cannot be picked with these values, in the row's order, for the line under the row.
    public func unavailableNotes(given values: [String: String]) -> [String] {
        choiceOptions.compactMap { opt in optionLimits?[opt.value].flatMap { $0.count == 2 && !Self.needsHold($0[0], given: values) ? $0[1] : nil } }
    }

    /// Evaluates the optional `needs` dependency (see `needsHold`).
    public func isVisible(given values: [String: String]) -> Bool {
        guard let needs else { return true }
        return Self.needsHold(needs, given: values)
    }

    /// The choices that can be picked with these values: those whose `option_limits` needs holds (the others stay listed, grayed).
    public func availableOptions(given values: [String: String]) -> [(value: String, label: String)] {
        choiceOptions.filter { isAvailable($0.value, given: values) }
    }
    public func isAvailable(_ value: String, given values: [String: String]) -> Bool {
        optionLimits?[value].map { $0.count != 2 || Self.needsHold($0[0], given: values) } ?? true
    }

    /// A choice that is no longer offered moves to the nearest one listed before it that is (120 fps → 60 fps, as the host itself does), else the first offered; nil when `value` stays.
    public func fallback(for value: String, given values: [String: String]) -> String? {
        guard kind == "choice", !isAvailable(value, given: values) else { return nil }
        let offered = availableOptions(given: values).map(\.value)
        let all = choiceOptions.map(\.value)
        if let i = all.firstIndex(of: value), let before = all[..<i].last(where: { offered.contains($0) }) { return before }
        return offered.first
    }

    /// Formats a range value as percentage and, when `base` is available, pixel resolution.
    public func formattedRangeLabel(for value: Double, handheld: Bool) -> String {
        guard value.isFinite, let pct = Int(exactly: (value * 100).rounded()) else {
            return String(format: "%.2f", value)
        }
        let percentText = "\(pct)%"
        guard let base else { return percentText }
        let dims = handheld ? base.handheld : base.docked
        guard dims.count == 2 else { return percentText }
        let w = Int((Double(dims[0]) * value).rounded())
        let h = Int((Double(dims[1]) * value).rounded())
        return "\(w) × \(h) (\(percentText))"
    }

    public enum CodingKeys: String, CodingKey {
        case env, kind, label, note
        case defaultValue = "default"
        case section, needs, level, base, options, min, max, step, on, off
        case limits
        case optionLimits = "option_limits"
    }
}

public extension Array where Element == LauncherSetting {
    /// The choices that change because another row made them unavailable (`option_limits`), each moved by `fallback`; values in `fixed` (env.txt) stay.
    func dependencyChanges(given values: [String: String], fixed: Set<String> = []) -> [String: String] {
        var now = values, changes: [String: String] = [:]
        for _ in 0..<count {   // a change can make another choice unavailable; the list is finite, so this settles
            var moved = false
            for s in self where !fixed.contains(s.env) {
                let current = now[s.env] ?? s.defaultValue
                if let to = s.fallback(for: current, given: now), to != current { now[s.env] = to; changes[s.env] = to; moved = true }
            }
            if !moved { break }
        }
        return changes
    }

    /// Preserves section ordering by first appearance, per `docs/frontends.md`.
    func orderedSections(basicOnly: Bool? = nil) -> [String] {
        let filtered: [LauncherSetting]
        if let basicOnly {
            filtered = self.filter { $0.isBasic == basicOnly }
        } else {
            filtered = self
        }
        return filtered.reduce(into: []) { acc, item in
            if !acc.contains(item.sectionTitle) {
                acc.append(item.sectionTitle)
            }
        }
    }
}
