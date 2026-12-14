import Foundation

/// Lets macOS check a new or re-signed game app ahead of the player's first start. macOS scans every file of an ad hoc
/// signed app the first time it runs (minutes for a large game, behind its "Verifying" window) and keeps the result until the
/// app changes. This runs the app's launcher with `--preflight`, which exits at once without the game (docs/frontends.md,
/// Starting a game), as a child of the GUI like a game's start, and reports when macOS let it through.
public final class LaunchCheck: @unchecked Sendable {
    public enum Outcome: Equatable, Sendable {
        case passed
        case stopped
        case timedOut
        case failed(String)
    }

    /// An external drive reads a large game in about 10 minutes.
    public static let defaultTimeout: TimeInterval = 15 * 60
    /// Seconds of processor time the launcher may use (the scan is macOS's own, not counted here).
    static let cpuLimitSeconds = 30

    private let lock = NSLock()
    private var process: Process?
    private var onEnd: (@Sendable (Outcome) -> Void)?

    private init(onEnd: @escaping @Sendable (Outcome) -> Void) { self.onEnd = onEnd }

    /// Starts the check; `onEnd` is called once, on any thread. `nil` for an app whose launcher does not list the command:
    /// that launcher would start the game.
    public static func start(
        _ game: GameBundle,
        timeout: TimeInterval = defaultTimeout,
        onEnd: @escaping @Sendable (Outcome) -> Void
    ) -> LaunchCheck? {
        guard game.canPreflight else { return nil }
        let check = LaunchCheck(onEnd: onEnd)
        let executable = game.executableURL.path
        // Not on the caller's thread: macOS may hold the start itself while it scans.
        DispatchQueue.global(qos: .userInitiated).async { check.run(executable) }
        DispatchQueue.global().asyncAfter(deadline: .now() + timeout) { [weak check] in check?.end(.timedOut) }
        return check
    }

    /// Ends the wait at once. The app stays usable: macOS checks it at its next start instead.
    public func stop() { end(.stopped) }

    private func run(_ executable: String) {
        let proc = Process()
        // The shell sets a limit the kernel enforces and becomes the launcher.
        proc.executableURL = URL(fileURLWithPath: "/bin/sh")
        proc.arguments = ["-c", "ulimit -t \(Self.cpuLimitSeconds); exec \"$0\" --preflight", executable]
        proc.standardInput = FileHandle.nullDevice
        proc.standardOutput = FileHandle.nullDevice
        proc.standardError = FileHandle.nullDevice
        proc.terminationHandler = { [weak self] p in
            self?.end(p.terminationStatus == 0 && p.terminationReason == .exit
                ? .passed : .failed("the launcher ended with status \(p.terminationStatus)"))
        }
        guard lock.withLock({ onEnd != nil }) else { return }   // stopped before it started
        do { try proc.run() } catch { end(.failed(error.localizedDescription)); return }
        let ended = lock.withLock { () -> Bool in process = proc; return onEnd == nil }
        if ended { Self.kill(proc) }   // stopped while it was starting
    }

    private func end(_ outcome: Outcome) {
        let (report, proc) = lock.withLock { () -> ((@Sendable (Outcome) -> Void)?, Process?) in
            defer { onEnd = nil }
            return (onEnd, process)
        }
        guard let report else { return }
        if let proc { Self.kill(proc) }
        report(outcome)
    }

    private static func kill(_ proc: Process) {
        if proc.isRunning { Darwin.kill(proc.processIdentifier, SIGKILL) }
    }
}
