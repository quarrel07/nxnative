import Foundation

/// How a built app compares with the checkout the GUI builds from, by the stamps the packer writes into it
/// (`DMCommit`: `git rev-parse --short=12 HEAD`, `+dirty` with uncommitted changes; `DMChain`: the shader chain).
public enum AppFreshness: Equatable, Sendable {
    /// Built from the checkout's commit, with its shader chain.
    case current
    /// Built with another shader chain: the checkout's tools now translate the game's shaders differently, and only a
    /// rebuild gives the app the new translation.
    case shadersStale(app: String, checkout: String)
    /// Built from an ancestor of the checkout's commit: the host and tools have moved on by `commits` commits (with a profile,
    /// only the commits that can change that game's build).
    case behind(commits: Int)
    /// Built from another commit than a bundled (non-git) app payload, with the same shader chain.
    case differentCommit(app: String, current: String)
    /// Built from a commit that is not in the checkout's history (another branch, a rebased one, or another clone).
    case notInHistory(commit: String)
    /// Nothing to compare: the app has no stamps, or the checkout could not be read.
    case unknown

    /// Worth a rebuild for certain: the shaders differ.
    public var needsRebuild: Bool {
        if case .shadersStale = self { return true }
        return false
    }

    /// Outdated compared to the checkout (stale shaders or behind the current commit).
    public var isOutdated: Bool {
        switch self {
        case .shadersStale, .behind, .differentCommit: return true
        case .current, .notInHistory, .unknown: return false
        }
    }

    public var summary: String {
        switch self {
        case .current:
            return "Up to date with the checkout"
        case .shadersStale(let app, let checkout):
            return "Shaders out of date (built with chain \(app), the checkout has \(checkout)): rebuild"
        case .behind(let n):
            return "Built \(n) commit\(n == 1 ? "" : "s") behind the checkout"
        case .differentCommit(let app, let current):
            return "Built from \(app) (bundled version is \(current)): rebuild to update"
        case .notInHistory(let commit):
            return "Built from \(commit), which is not in the checkout's current branch: switch to that branch before rebuilding"
        case .unknown:
            return "No build stamps to compare"
        }
    }
}

/// The checkout's side of the comparison: its shader chain and HEAD, read once per refresh.
public struct CheckoutState: Equatable, Sendable {
    public let chain: String?
    public let head: String?
    public let hasGitHistory: Bool

    public init(chain: String?, head: String?, hasGitHistory: Bool = true) {
        self.chain = chain
        self.head = head
        self.hasGitHistory = hasGitHistory
    }

    /// Runs git in a checkout: (exit status, standard output), or nil when git cannot be started.
    public typealias Git = @Sendable (_ args: [String]) -> (status: Int32, output: String)?

    public static func read(repoRoot: URL, git: Git) -> CheckoutState {
        let header = repoRoot.appendingPathComponent("dm/gfx/nvn/dmsh_chain.h")
        let text = (try? String(contentsOf: header, encoding: .utf8)) ?? ""
        let chain = text.range(of: #"DMSH_CHAIN\s+"([0-9a-f]+)""#, options: .regularExpression).map { match -> String in
            let quoted = text[match].split(separator: "\"")
            return quoted.count > 1 ? String(quoted[1]) : ""
        }.flatMap { $0.isEmpty ? nil : $0 }
        let gitHead = git(["rev-parse", "--short=12", "HEAD"]).flatMap { result -> String? in
            guard result.status == 0 else { return nil }
            let value = result.output.trimmingCharacters(in: .whitespacesAndNewlines)
            return value.isEmpty ? nil : value
        }
        if let gitHead {
            return CheckoutState(chain: chain, head: gitHead, hasGitHistory: true)
        }
        if let stamped = RepoLocator.bundledCommit(at: repoRoot) {
            return CheckoutState(chain: chain, head: stamped, hasGitHistory: false)
        }
        return CheckoutState(chain: chain, head: nil)
    }

    /// `/usr/bin/git -C <repo>`, with no terminal and git's own messages discarded.
    public static func systemGit(repoRoot: URL) -> Git {
        let repo = repoRoot.path
        return { args in
            let proc = Process()
            proc.executableURL = URL(fileURLWithPath: "/usr/bin/git")
            proc.arguments = ["-C", repo] + args
            let out = Pipe()
            proc.standardOutput = out
            proc.standardError = FileHandle.nullDevice
            proc.standardInput = FileHandle.nullDevice
            do { try proc.run() } catch { return nil }
            let data = out.fileHandleForReading.readDataToEndOfFile()
            proc.waitUntilExit()
            return (proc.terminationStatus, String(decoding: data, as: UTF8.self))
        }
    }

    /// How an app stamped with `appChain` and `appCommit` compares with this checkout. The commit is compared without its
    /// `+dirty` mark (uncommitted changes cannot be compared). An app from a commit outside the checkout's history (another
    /// branch) is reported as such whatever its chain: its shaders may be newer than the checkout's, and a rebuild from here
    /// would take it back. Otherwise a different chain means stale shaders, then the commit says how far behind it is.
    public func freshness(appChain: String?, appCommit: String?, profile: String? = nil, git: Git) -> AppFreshness {
        if !hasGitHistory {
            if let appChain, let chain, appChain != chain {
                return .shadersStale(app: appChain, checkout: chain)
            }
            if let head, let raw = appCommit?.trimmingCharacters(in: .whitespacesAndNewlines), !raw.isEmpty {
                let cleanHead = stripDirty(head)
                let cleanApp = stripDirty(raw)
                if cleanHead.hasPrefix(cleanApp) || cleanApp.hasPrefix(cleanHead) { return .current }
                return .differentCommit(app: cleanApp, current: cleanHead)
            }
            return (appChain != nil && chain != nil) ? .current : .unknown
        }
        let relation = commitRelation(appCommit, profile: profile, git: git)
        if let relation, case .notInHistory = relation { return relation }
        if let appChain, let chain, appChain != chain {
            return .shadersStale(app: appChain, checkout: chain)
        }
        guard let relation else { return (appChain != nil && chain != nil) ? .current : .unknown }   // the same chain, no commit to compare
        return relation
    }

    /// Every game profile folder (dm/games/ and a 16-digit title ID), excluded: one game's patches never go into another's app.
    static let otherGamesPathspec = ":(exclude,glob)dm/games/" + String(repeating: "[0-9A-Fa-f]", count: 16) + "/**"

    /// Documentation and test folders, excluded: no game build reads them. Only folders that gui/bundle_repo.py also leaves out
    /// of the build files in NxNative.app (games are built from those, without them); anything else still counts.
    static let docsAndTestsPathspec = ["docs", "dm/host/tests", "dm/gfx/tests", "dm/tools/tests", "dm/ios/tests"].map { ":(exclude)\($0)" }

    /// The files that go into every game's app: everything but the profiles, the GUI app's sources, documentation and tests.
    static let sharedPathspec = ["--", ".", otherGamesPathspec, ":(exclude)gui"] + docsAndTestsPathspec

    private func stripDirty(_ commit: String) -> String {
        commit.hasSuffix("+dirty") ? String(commit.dropLast("+dirty".count)) : commit
    }

    /// The app's commit against HEAD: .current, .behind, .notInHistory, .unknown when git fails, or nil when there is no
    /// commit to compare (the app has no stamp, or the checkout no HEAD). With a profile (the game's folder name in dm/games,
    /// its title ID), only the commits that can change that game's build count: those that touch its own folder, or anything
    /// outside dm/games/<title ID>/, gui/, docs/ and the test folders (none of those go into this game's app).
    private func commitRelation(_ appCommit: String?, profile: String? = nil, git: Git) -> AppFreshness? {
        guard let head, let raw = appCommit?.trimmingCharacters(in: .whitespacesAndNewlines), !raw.isEmpty else { return nil }
        let cleanHead = stripDirty(head)
        let commit = stripDirty(raw)
        if cleanHead.hasPrefix(commit) || commit.hasPrefix(cleanHead) { return .current }
        guard let ancestor = git(["merge-base", "--is-ancestor", commit, "HEAD"]) else { return .unknown }
        if ancestor.status != 0 {
            // Not in HEAD's history. Every fork update rebases our commits onto upstream, so an app built before it carries a
            // commit that now exists only as an older copy: the same changes under another hash. While git still has that
            // commit, compare by content below; only a commit git no longer has is from another branch as far as we can tell.
            guard let known = git(["cat-file", "-e", "\(commit)^{commit}"]), known.status == 0 else { return .notInHistory(commit: commit) }
        }
        // The commits HEAD has that the app's commit doesn't, leaving out copies of the same change (--cherry-pick: a rebased
        // commit counts as already built). For an ancestor this is exactly commit..HEAD.
        let range = ["--cherry-pick", "--right-only", "\(commit)...HEAD"]
        if let profile, !profile.isEmpty {
            // Nothing that goes into this game's app differs from the app's commit (for example a change and its revert, or
            // only other games' and the GUI's files): current, however many commits lie between.
            let sharedPaths = Self.sharedPathspec, ownPaths = ["--", "dm/games/\(profile)"]
            if git(["diff", "--quiet", commit, "HEAD"] + sharedPaths)?.status == 0,
               git(["diff", "--quiet", commit, "HEAD"] + ownPaths)?.status == 0 { return .current }
            guard let shared = git(["rev-list"] + range + sharedPaths),
                  shared.status == 0,
                  let own = git(["rev-list"] + range + ownPaths), own.status == 0 else { return .unknown }
            let lines = { (s: String) in s.split(whereSeparator: \.isNewline).map(String.init) }
            let n = Set(lines(shared.output) + lines(own.output)).count
            return n == 0 ? .current : .behind(commits: n)
        }
        guard let count = git(["rev-list", "--count"] + range), count.status == 0,
              let n = Int(count.output.trimmingCharacters(in: .whitespacesAndNewlines)) else { return .unknown }
        return n == 0 ? .current : .behind(commits: n)
    }
}
