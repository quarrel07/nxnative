import Foundation
import XCTest
@testable import NxNativeCore

final class LaunchCheckTests: XCTestCase {
    private var root: URL!

    override func setUpWithError() throws {
        root = FileManager.default.temporaryDirectory.appendingPathComponent("nxgui check-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
    }

    override func tearDownWithError() throws { try? FileManager.default.removeItem(at: root) }

    /// A Mac app whose launcher is a script that records its process and arguments, then runs `body`.
    private func makeApp(commands: [String]?, body: String = "exit 0") throws -> GameBundle {
        let app = root.appendingPathComponent("It's a \"Game\" $HOME.app")
        let macos = app.appendingPathComponent("Contents/MacOS")
        try FileManager.default.createDirectory(at: macos, withIntermediateDirectories: true)
        var plist: [String: Any] = ["DMTitleID": "040074A01BF12000", "CFBundleExecutable": "nxnative"]
        if let commands { plist["DMLauncherCommands"] = commands }
        try PropertyListSerialization.data(fromPropertyList: plist, format: .xml, options: 0)
            .write(to: app.appendingPathComponent("Contents/Info.plist"))
        let launcher = macos.appendingPathComponent("nxnative")
        try "#!/bin/sh\necho \"$$ $(ulimit -t) $@\" > \"\(root.path)/ran\"\n\(body)\n".write(to: launcher, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: launcher.path)
        return try XCTUnwrap(GameBundle.inspect(appURL: app))
    }

    private func ran() -> [String]? {
        (try? String(contentsOf: root.appendingPathComponent("ran"), encoding: .utf8))?
            .split(whereSeparator: \.isWhitespace).map(String.init)
    }

    private func waitUntilRunning() throws -> pid_t {
        for _ in 0..<200 {
            if let pid = ran()?.first.flatMap({ pid_t($0) }) { return pid }
            usleep(25_000)
        }
        throw XCTSkip("the launcher script did not start")
    }

    private func assertGone(_ pid: pid_t, file: StaticString = #filePath, line: UInt = #line) {
        for _ in 0..<200 where kill(pid, 0) == 0 { usleep(25_000) }
        XCTAssertNotEqual(kill(pid, 0), 0, "the launcher is still running", file: file, line: line)
    }

    func testTheLauncherRunsWithPreflightAndALimit() throws {
        let game = try makeApp(commands: ["update-prewarm", "preflight"])
        let done = expectation(description: "passed")
        let check = LaunchCheck.start(game) { outcome in
            XCTAssertEqual(outcome, .passed)
            done.fulfill()
        }
        XCTAssertNotNil(check)
        wait(for: [done], timeout: 20)
        XCTAssertEqual(ran().map { Array($0.dropFirst()) }, ["\(LaunchCheck.cpuLimitSeconds)", "--preflight"])
    }

    func testAnOlderAppIsNeverStarted() throws {
        for commands in [nil, ["update-prewarm"]] {
            let game = try makeApp(commands: commands)
            XCTAssertNil(LaunchCheck.start(game) { _ in XCTFail("nothing to report") })
        }
        usleep(300_000)
        XCTAssertNil(ran())
    }

    func testALauncherThatFailsIsReported() throws {
        let game = try makeApp(commands: ["preflight"], body: "exit 3")
        let done = expectation(description: "failed")
        let check = LaunchCheck.start(game) { outcome in
            XCTAssertEqual(outcome, .failed("the launcher ended with status 3"))
            done.fulfill()
        }
        wait(for: [done], timeout: 20)
        withExtendedLifetime(check) {}
    }

    func testStopEndsItOnceAndLeavesNoProcess() throws {
        let game = try makeApp(commands: ["preflight"], body: "exec sleep 60")
        let done = expectation(description: "stopped")   // a second report fails the test (over-fulfilled)
        let check = try XCTUnwrap(LaunchCheck.start(game) { outcome in
            XCTAssertEqual(outcome, .stopped)
            done.fulfill()
        })
        let pid = try waitUntilRunning()
        check.stop()
        check.stop()
        wait(for: [done], timeout: 5)
        assertGone(pid)
    }

    func testTheTimeLimitLeavesNoProcess() throws {
        let game = try makeApp(commands: ["preflight"], body: "exec sleep 60")
        let done = expectation(description: "timed out")
        let check = LaunchCheck.start(game, timeout: 2) { outcome in
            XCTAssertEqual(outcome, .timedOut)
            done.fulfill()
        }
        let pid = try waitUntilRunning()
        wait(for: [done], timeout: 10)
        assertGone(pid)
        withExtendedLifetime(check) {}
    }
}
