import Foundation
import XCTest
@testable import NxNativeCore

final class AppFreshnessTests: XCTestCase {
    /// A git that knows one history: `old` is 3 commits behind HEAD; anything else is on another branch.
    private let git: CheckoutState.Git = { args in
        switch args {
        case ["rev-parse", "--short=12", "HEAD"]: return (0, "aaaaaaaaaaaa\n")
        case ["merge-base", "--is-ancestor", "bbbbbbbbbbbb", "HEAD"]: return (0, "")
        case ["rev-list", "--count", "--cherry-pick", "--right-only", "bbbbbbbbbbbb...HEAD"]: return (0, "3\n")
        case let a where a.first == "merge-base": return (1, "")
        default: return (128, "")
        }
    }

    private let checkout = CheckoutState(chain: "f0ec029c3651", head: "aaaaaaaaaaaa")

    func testTheShaderChainDecidesFirst() {
        let f = checkout.freshness(appChain: "2efd6f579f3e", appCommit: "aaaaaaaaaaaa", git: git)
        XCTAssertEqual(f, .shadersStale(app: "2efd6f579f3e", checkout: "f0ec029c3651"))
        XCTAssertTrue(f.needsRebuild)
        // from an older commit too
        XCTAssertEqual(checkout.freshness(appChain: "2efd6f579f3e", appCommit: "bbbbbbbbbbbb", git: git),
                       .shadersStale(app: "2efd6f579f3e", checkout: "f0ec029c3651"))
    }

    func testAnAppFromAnotherBranchIsNotCalledStale() {
        // built on a branch with a newer chain than the checkout's: rebuilding here would go back
        let f = checkout.freshness(appChain: "1234567890ab", appCommit: "cccccccccccc+dirty", git: git)
        XCTAssertEqual(f, .notInHistory(commit: "cccccccccccc"))
        XCTAssertFalse(f.needsRebuild)
    }

    func testCommitsAreComparedWithoutTheDirtyMark() {
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "aaaaaaaaaaaa+dirty", git: git), .current)
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "bbbbbbbbbbbb+dirty", git: git), .behind(commits: 3))
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "cccccccccccc", git: git), .notInHistory(commit: "cccccccccccc"))
        XCTAssertFalse(AppFreshness.behind(commits: 3).needsRebuild)
    }

    func testMissingStampsOrCheckout() {
        XCTAssertEqual(checkout.freshness(appChain: nil, appCommit: nil, git: git), .unknown)
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: nil, git: git), .current)
        let noGit = CheckoutState(chain: "f0ec029c3651", head: nil)
        XCTAssertEqual(noGit.freshness(appChain: "f0ec029c3651", appCommit: "bbbbbbbbbbbb", git: { _ in nil }), .current)
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "bbbbbbbbbbbb", git: { _ in nil }), .unknown)
    }

    func testReadingTheCheckout() throws {
        let repo = FileManager.default.temporaryDirectory.appendingPathComponent("nxgui-chain-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: repo) }
        let nvn = repo.appendingPathComponent("dm/gfx/nvn")
        try FileManager.default.createDirectory(at: nvn, withIntermediateDirectories: true)
        try "#pragma once\n#define DMSH_CHAIN \"f0ec029c3651\"\n".write(to: nvn.appendingPathComponent("dmsh_chain.h"), atomically: true, encoding: .utf8)
        XCTAssertEqual(CheckoutState.read(repoRoot: repo, git: git), CheckoutState(chain: "f0ec029c3651", head: "aaaaaaaaaaaa"))
        XCTAssertEqual(CheckoutState.read(repoRoot: repo.appendingPathComponent("missing"), git: { _ in nil }), CheckoutState(chain: nil, head: nil))
    }

    func testBundledRepoWithoutGitHistory() throws {
        let repo = FileManager.default.temporaryDirectory.appendingPathComponent("nxgui-bundled-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: repo) }
        let nvn = repo.appendingPathComponent("dm/gfx/nvn")
        try FileManager.default.createDirectory(at: nvn, withIntermediateDirectories: true)
        try "#pragma once\n#define DMSH_CHAIN \"f0ec029c3651\"\n".write(to: nvn.appendingPathComponent("dmsh_chain.h"), atomically: true, encoding: .utf8)
        try "aaaaaaaaaaaa\n".write(to: repo.appendingPathComponent(".nxnative-commit"), atomically: true, encoding: .utf8)

        let noGit: CheckoutState.Git = { _ in (128, "") }
        let state = CheckoutState.read(repoRoot: repo, git: noGit)
        XCTAssertEqual(state, CheckoutState(chain: "f0ec029c3651", head: "aaaaaaaaaaaa", hasGitHistory: false))
        XCTAssertEqual(state.freshness(appChain: "f0ec029c3651", appCommit: "aaaaaaaaaaaa+dirty", git: noGit), .current)
        XCTAssertEqual(state.freshness(appChain: "f0ec029c3651", appCommit: "bbbbbbbbbbbb", git: noGit),
                       .differentCommit(app: "bbbbbbbbbbbb", current: "aaaaaaaaaaaa"))
        XCTAssertEqual(state.freshness(appChain: "2efd6f579f3e", appCommit: "bbbbbbbbbbbb", git: noGit),
                       .shadersStale(app: "2efd6f579f3e", checkout: "f0ec029c3651"))
    }

    func testIsOutdatedMatchesRebuildableStates() {
        XCTAssertTrue(AppFreshness.shadersStale(app: "a", checkout: "b").isOutdated)
        XCTAssertTrue(AppFreshness.behind(commits: 1).isOutdated)
        XCTAssertTrue(AppFreshness.differentCommit(app: "a", current: "b").isOutdated)
        XCTAssertFalse(AppFreshness.current.isOutdated)
        XCTAssertFalse(AppFreshness.notInHistory(commit: "a").isOutdated)
        XCTAssertFalse(AppFreshness.unknown.isOutdated)
    }

    /// A commit that only touches another game's profile does not make this game's app behind; its own profile's and shared files' commits do, once each.
    func testOnlyCommitsThatCanChangeTheGameCount() {
        let spec = CheckoutState.otherGamesPathspec
        let history: CheckoutState.Git = { args in
            switch args {
            case ["merge-base", "--is-ancestor", "bbbbbbbbbbbb", "HEAD"]: return (0, "")
            case ["rev-list", "--cherry-pick", "--right-only", "bbbbbbbbbbbb...HEAD", "--", ".", spec, ":(exclude)gui"]: return (0, "")              // only other games' folders changed
            case ["rev-list", "--cherry-pick", "--right-only", "bbbbbbbbbbbb...HEAD", "--", "dm/games/0100000000000001"]: return (0, "")
            case ["rev-list", "--cherry-pick", "--right-only", "bbbbbbbbbbbb...HEAD", "--", "dm/games/0100000000000002"]: return (0, "c1\nc2\n")
            default: return (128, "")
            }
        }
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "bbbbbbbbbbbb", profile: "0100000000000001", git: history), .current)
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "bbbbbbbbbbbb", profile: "0100000000000002", git: history), .behind(commits: 2))
        let shared: CheckoutState.Git = { args in
            switch args {
            case ["merge-base", "--is-ancestor", "bbbbbbbbbbbb", "HEAD"]: return (0, "")
            case ["rev-list", "--cherry-pick", "--right-only", "bbbbbbbbbbbb...HEAD", "--", ".", spec, ":(exclude)gui"]: return (0, "c1\nc3\n")
            case ["rev-list", "--cherry-pick", "--right-only", "bbbbbbbbbbbb...HEAD", "--", "dm/games/0100000000000002"]: return (0, "c1\nc2\n")
            default: return (128, "")
            }
        }
        // c1 touches both its profile and a shared file: counted once
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "bbbbbbbbbbbb", profile: "0100000000000002", git: shared), .behind(commits: 3))
    }

    /// After a fork update rebases our commits, an app's commit is no longer an ancestor of HEAD but git still has it:
    /// it is compared by content (rebased copies don't count), not called another branch.
    func testARebasedBuildIsComparedNotCalledAnotherBranch() {
        let spec = CheckoutState.otherGamesPathspec
        let rebased: CheckoutState.Git = { args in
            switch args {
            case ["merge-base", "--is-ancestor", "dddddddddddd", "HEAD"]: return (1, "")
            case ["cat-file", "-e", "dddddddddddd^{commit}"]: return (0, "")
            case ["rev-list", "--cherry-pick", "--right-only", "dddddddddddd...HEAD", "--", ".", spec, ":(exclude)gui"]: return (0, "u1\n")
            case ["rev-list", "--cherry-pick", "--right-only", "dddddddddddd...HEAD", "--", "dm/games/0100000000000001"]: return (0, "")
            default: return (128, "")
            }
        }
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "dddddddddddd", profile: "0100000000000001", git: rebased), .behind(commits: 1))
        // a commit git doesn't have is still another branch
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "eeeeeeeeeeee", profile: "0100000000000001", git: rebased), .notInHistory(commit: "eeeeeeeeeeee"))
    }

    /// A change and its revert leave the game's files as they were: current, though two commits lie between.
    func testNoDifferenceInTheGamesFilesIsCurrent() {
        let spec = CheckoutState.otherGamesPathspec
        let reverted: CheckoutState.Git = { args in
            switch args {
            case ["merge-base", "--is-ancestor", "bbbbbbbbbbbb", "HEAD"]: return (0, "")
            case ["diff", "--quiet", "bbbbbbbbbbbb", "HEAD", "--", ".", spec, ":(exclude)gui"]: return (0, "")
            case ["diff", "--quiet", "bbbbbbbbbbbb", "HEAD", "--", "dm/games/0100000000000001"]: return (0, "")
            case ["rev-list", "--cherry-pick", "--right-only", "bbbbbbbbbbbb...HEAD", "--", ".", spec, ":(exclude)gui"]: return (0, "c1\nc2\n")
            default: return (128, "")
            }
        }
        XCTAssertEqual(checkout.freshness(appChain: "f0ec029c3651", appCommit: "bbbbbbbbbbbb", profile: "0100000000000001", git: reverted), .current)
    }
}
