import Foundation

/// Fork updater (quarrel07/nxnative). An app built from our checkout carries `NxForkCheckout` (the checkout's path) and
/// `NxForkCommit` (the commit it was built from) in its Info.plist. Such an app never downloads seedds' release: "Check for
/// Updates" (and the check at launch) offers only fork-release's own commits the app was not built from, and installing builds
/// NxNative.app from fork-release as it is. Upstream's commits come in only from "Check for Upstream Changes…", whose install
/// rebases fork-release onto upstream first (gui/fork_update.sh does the git and build work).
public enum ForkUpdater {
    public struct Fork: Equatable, Sendable {
        public let checkout: URL
        public let builtCommit: String
    }

    /// The fork this app was built from, or nil for an app built elsewhere (which keeps the stock updater).
    public static func fork(bundle: Bundle = .main) -> Fork? {
        guard let path = bundle.object(forInfoDictionaryKey: "NxForkCheckout") as? String, !path.isEmpty else { return nil }
        let url = URL(fileURLWithPath: path, isDirectory: true)
        guard FileManager.default.isExecutableFile(atPath: url.appendingPathComponent("gui/fork_update.sh").path) else { return nil }
        return Fork(checkout: url, builtCommit: (bundle.object(forInfoDictionaryKey: "NxForkCommit") as? String) ?? "")
    }

    /// The tag of an update that brings in upstream's commits (Check for Upstream Changes); "fork-release" builds the fork as it is.
    public static let upstreamTag = "fork-upstream"

    /// upstream false (the automatic check and Check for Updates): nil unless fork-release has commits this app was not built
    /// from; upstream's commits are never offered here. upstream true (Check for Upstream Changes): nil unless upstream has
    /// commits fork-release lacks; installing rebases onto them.
    public static func check(_ fork: Fork, upstream: Bool = false) async throws -> AppReleaseInfo? {
        let (status, out, err) = try await run(fork, ["check", fork.checkout.path, fork.builtCommit], onLine: nil)
        guard status == 0 else { throw AppUpdateError.networkFailure(err.isEmpty ? "fork_update.sh check exited with \(status)." : err) }
        var behind = 0, local = 0, upstreamHead = "", notes: [String] = [], mine: [String] = []
        for line in out.split(separator: "\n").map(String.init) {
            if line.hasPrefix("BEHIND ") { behind = Int(line.dropFirst(7)) ?? 0 }
            else if line.hasPrefix("LOCAL ") { local = Int(line.dropFirst(6)) ?? 0 }
            else if line.hasPrefix("UPSTREAM ") { upstreamHead = String(line.dropFirst(9)) }
            else if line.hasPrefix("NOTE ") { notes.append("• " + line.dropFirst(5)) }
            else if line.hasPrefix("MINE ") { mine.append("• " + line.dropFirst(5)) }
        }
        if !upstream {
            guard local > 0 else { return nil }
            let commits = URL(string: "https://github.com/quarrel07/nxnative/commits/fork-release")!
            return AppReleaseInfo(tagName: "fork-release", version: "\(local) fork commit\(local == 1 ? "" : "s") to build",
                                  buildNumber: 0, assetName: "NxNative.app (built from \(fork.checkout.lastPathComponent))",
                                  downloadURL: commits, htmlURL: commits, notes: releaseNotes(upstream: [], upstreamHead: "", fork: mine))
        }
        guard behind > 0 else { return nil }
        var parts: [String] = []
        if behind > 0 { parts.append("\(behind) upstream commit\(behind == 1 ? "" : "s")") }
        if local > 0 { parts.append("\(local) fork commit\(local == 1 ? "" : "s")") }
        // The sheet shows `version` as its headline: "1 upstream commit and 2 fork commits to bring in".
        let compare = URL(string: "https://github.com/quarrel07/nxnative/compare/fork-release...seedds:nxnative:main")!
        return AppReleaseInfo(tagName: upstreamTag, version: parts.joined(separator: " and ") + " to bring in",
                              buildNumber: 0, assetName: "NxNative.app (built from \(fork.checkout.lastPathComponent))",
                              downloadURL: compare, htmlURL: compare, notes: releaseNotes(upstream: notes, upstreamHead: upstreamHead, fork: mine))
    }

    /// The sheet's list: a "## " line heads each section (upstream's commits, then ours), "• " lines are its commits.
    static func releaseNotes(upstream: [String], upstreamHead: String, fork: [String]) -> String {
        var lines: [String] = []
        if !upstream.isEmpty {
            lines.append("## From upstream nxnative" + (upstreamHead.isEmpty ? "" : " (main \(upstreamHead.prefix(7)))"))
            lines += upstream
        }
        if !fork.isEmpty {
            lines.append("## Our fork's changes since this app was built")
            lines += fork
        }
        return lines.joined(separator: "\n")
    }

    /// Rebases, builds and stages the new app beside `targetAppURL` (same volume, for the swap helper's atomic rename).
    /// `stage` gets each step's description. Throws with the script's own message when it stops (dirty checkout, conflict, failed build).
    public static func buildAndStage(_ fork: Fork, upstream: Bool, targetAppURL: URL, stage: @escaping @Sendable (String) -> Void) async throws -> URL {
        let (status, out, err) = try await run(fork, ["update", fork.checkout.path] + (upstream ? ["--upstream"] : []), onLine: { line in
            if line.hasPrefix("STAGE ") { stage(String(line.dropFirst(6))) }
        })
        guard status == 0, let appLine = out.split(separator: "\n").last(where: { $0.hasPrefix("APP ") }) else {
            throw AppUpdateError.stageFailed(err.isEmpty ? "fork_update.sh update exited with \(status)." : err)
        }
        let built = URL(fileURLWithPath: String(appLine.dropFirst(4)), isDirectory: true)
        try AppUpdater.validateAppBundle(at: built)
        stage("Staging NxNative.app…")
        let staged = targetAppURL.standardizedFileURL.deletingLastPathComponent().appendingPathComponent(".NxNative-update-\(UUID().uuidString).app")
        let copy = Process()
        copy.executableURL = URL(fileURLWithPath: "/usr/bin/ditto")
        copy.arguments = [built.path, staged.path]
        try copy.run(); copy.waitUntilExit()
        guard copy.terminationStatus == 0 else {
            try? FileManager.default.removeItem(at: staged)
            throw AppUpdateError.stageFailed("ditto exited with code \(copy.terminationStatus).")
        }
        try AppUpdater.validateAppBundle(at: staged)
        return staged
    }

    /// Runs gui/fork_update.sh in its own process group and ends the whole group when the task is cancelled.
    private static func run(_ fork: Fork, _ args: [String], onLine: (@Sendable (String) -> Void)?) async throws -> (Int32, String, String) {
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/bin/bash")
        // setsid gives the script (and the swift build, git it starts) a process group of their own to end together.
        proc.arguments = ["-c", "exec /usr/bin/perl -e 'use POSIX qw(setsid); setsid(); exec @ARGV' -- \"$@\"", "--",
                          fork.checkout.appendingPathComponent("gui/fork_update.sh").path] + args
        proc.currentDirectoryURL = fork.checkout
        proc.standardInput = FileHandle.nullDevice
        let outPipe = Pipe(), errPipe = Pipe()
        proc.standardOutput = outPipe; proc.standardError = errPipe

        final class Buffer: @unchecked Sendable {
            let lock = NSLock(); var out = Data(); var err = Data(); var pending = Data()
        }
        let buf = Buffer()
        outPipe.fileHandleForReading.readabilityHandler = { h in
            let d = h.availableData
            guard !d.isEmpty else { return }
            buf.lock.lock(); buf.out.append(d); buf.pending.append(d)
            var lines: [String] = []
            while let nl = buf.pending.firstIndex(of: 0x0a) {
                lines.append(String(decoding: buf.pending[buf.pending.startIndex..<nl], as: UTF8.self))
                buf.pending.removeSubrange(buf.pending.startIndex...nl)
            }
            buf.lock.unlock()
            lines.forEach { onLine?($0) }
        }
        errPipe.fileHandleForReading.readabilityHandler = { h in
            let d = h.availableData
            guard !d.isEmpty else { return }
            buf.lock.lock(); buf.err.append(d); buf.lock.unlock()
        }
        let status: Int32 = try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { (cont: CheckedContinuation<Int32, Error>) in
                proc.terminationHandler = { p in cont.resume(returning: p.terminationStatus) }
                do { try proc.run() } catch { cont.resume(throwing: error) }
            }
        } onCancel: {
            if proc.isRunning { kill(-proc.processIdentifier, SIGTERM) }
        }
        // Drain what is left in the pipes after exit.
        outPipe.fileHandleForReading.readabilityHandler = nil
        errPipe.fileHandleForReading.readabilityHandler = nil
        let restOut = outPipe.fileHandleForReading.readDataToEndOfFile(), restErr = errPipe.fileHandleForReading.readDataToEndOfFile()
        let (out, err) = buf.lock.withLock { () -> (String, String) in
            buf.out.append(restOut); buf.err.append(restErr)
            return (String(decoding: buf.out, as: UTF8.self), String(decoding: buf.err, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines))
        }
        try Task.checkCancellation()
        return (status, out, err)
    }
}
