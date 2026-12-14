import AppKit
import NxNativeCore
import SwiftUI

struct AppUpdateSheetView: View {
    @Bindable var state: AppState
    let onClose: () -> Void

    /// Built from our fork (quarrel07/nxnative): updates come from the checkout, not seedds' releases.
    var isFork: Bool = ForkUpdater.fork() != nil
    var canReplaceInPlace: Bool = AppUpdater.canReplaceInPlace(appURL: Bundle.main.bundleURL).ok

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(spacing: 12) {
                Image(systemName: "arrow.down.app.fill")
                    .font(.system(size: 32))
                    .foregroundStyle(Color.accentColor)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Software Update")
                        .font(.headline)
                    Text("Installed: \(state.currentAppVersion)")
                        .font(.caption.monospaced())
                        .foregroundStyle(.secondary)
                }
                Spacer()
            }

            Divider()

            content
                .frame(maxWidth: .infinity, alignment: .leading)

            footer
                .padding(.top, 4)
        }
        .padding(20)
        // The sheet takes its height from what it shows, so nothing is cut off at the top or bottom.
        .fixedSize(horizontal: false, vertical: true)
    }

    @ViewBuilder
    private var content: some View {
        switch state.updateStatus {
        case .idle:
            Text(isFork ? "Check upstream nxnative for changes to bring into our fork." : "Check GitHub Releases for the latest version of NxNative.app.")
                .font(.subheadline)
                .foregroundStyle(.secondary)

        case .checking:
            HStack(spacing: 10) {
                ProgressView().controlSize(.small)
                Text(isFork ? "Checking upstream nxnative for new commits…" : "Checking GitHub Releases for a newer NxNative.app…")
                    .font(.subheadline)
            }

        case .upToDate(let current):
            HStack(spacing: 8) {
                Image(systemName: "checkmark.circle.fill")
                    .foregroundStyle(.green)
                Text("NxNative.app is up to date (\(current)).")
                    .font(.subheadline)
            }

        case .available(let release):
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 8) {
                    Text(isFork ? release.version.prefix(1).uppercased() + release.version.dropFirst() : "Version \(release.version) is available")
                        .font(.title3.weight(.semibold))
                    if let size = release.sizeBytes, size > 0 {
                        Text("(\(ByteCountFormatter.string(fromByteCount: size, countStyle: .file)))")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }

                Text(isFork
                     ? "Update & Relaunch puts our changes on top of upstream's, builds NxNative.app and restarts it. If upstream changed the same code as one of our changes, nothing is changed and the update stops."
                     : "Updating NxNative.app also brings in the latest built-in nxnative build files so Rebuild Outdated can refresh your games.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)

                if isFork, !release.notes.isEmpty {
                    let lines = release.notes.split(separator: "\n").map(String.init)
                    Group {
                        // Up to 12 lines: the box is as tall as the list. More: a fixed 260 pt box that scrolls, like macOS's own update notes.
                        if lines.count > 12 {
                            ScrollView { commitList(lines) }
                                .frame(height: 260)
                        } else {
                            commitList(lines)
                        }
                    }
                    .background(.quaternary.opacity(0.5), in: RoundedRectangle(cornerRadius: 8))
                }

                if !canReplaceInPlace {
                    Text("This copy cannot be replaced in place (for example, it is running outside a writable Applications folder). Downloading will open the verified DMG so you can drag NxNative.app into Applications.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .fixedSize(horizontal: false, vertical: true)
                }

                if state.isBuildBusy || !state.runningGameIDs.isEmpty {
                    HStack(spacing: 6) {
                        Image(systemName: "exclamationmark.triangle.fill").foregroundStyle(.orange)
                        Text("Finish or stop running builds and games before installing the update.")
                            .font(.caption)
                    }
                }
            }

        case .downloading(let release, let fraction, let received, let total):
            VStack(alignment: .leading, spacing: 8) {
                Text("Downloading \(release.assetName)…")
                    .font(.subheadline.weight(.medium))
                if let fraction {
                    ProgressView(value: fraction)
                        .progressViewStyle(.linear)
                } else {
                    ProgressView()
                        .progressViewStyle(.linear)
                }
                let receivedText = ByteCountFormatter.string(fromByteCount: received, countStyle: .file)
                let totalText = total > 0 ? " of \(ByteCountFormatter.string(fromByteCount: total, countStyle: .file))" : ""
                Text("\(receivedText)\(totalText)")
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(.secondary)
            }

        case .installing(_, let stage):
            HStack(spacing: 10) {
                ProgressView().controlSize(.small)
                Text(stage)
                    .font(.subheadline)
            }

        case .readyToOpenDMG(let release, _, let reason):
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    Image(systemName: "checkmark.circle.fill").foregroundStyle(.green)
                    Text("Downloaded & verified \(release.assetName)")
                        .font(.subheadline.weight(.medium))
                }
                Text(reason)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)
            }

        case .failed(let message):
            VStack(alignment: .leading, spacing: 8) {
                HStack(alignment: .top, spacing: 8) {
                    Image(systemName: "xmark.octagon.fill").foregroundStyle(.red)
                    Text(message)
                        .font(.subheadline)
                        .textSelection(.enabled)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
    }

    /// "## " lines head a section; "• " lines are its commits.
    private func commitList(_ lines: [String]) -> some View {
        VStack(alignment: .leading, spacing: 4) {
            ForEach(Array(lines.enumerated()), id: \.offset) { i, line in
                if line.hasPrefix("## ") {
                    Text(line.dropFirst(3))
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(.secondary)
                        .padding(.top, i == 0 ? 0 : 8)
                } else {
                    HStack(alignment: .firstTextBaseline, spacing: 6) {
                        Text("•").foregroundStyle(.tertiary)
                        Text(line.hasPrefix("• ") ? String(line.dropFirst(2)) : line)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    .font(.callout)
                }
            }
        }
        .textSelection(.enabled)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(10)
    }

    @ViewBuilder
    private var footer: some View {
        HStack {
            if let release = state.updateStatus.availableRelease {
                Button(isFork ? "Compare on GitHub" : "Release Notes") {
                    NSWorkspace.shared.open(release.htmlURL)
                }
            }

            Spacer()

            switch state.updateStatus {
            case .idle:
                Button("Close", action: onClose)
                    .keyboardShortcut(.cancelAction)
                Button("Check Now") {
                    state.checkForUpdates(userInitiated: true)
                }
                .buttonStyle(.borderedProminent)

            case .checking:
                Button("Close", action: onClose)
                    .keyboardShortcut(.cancelAction)

            case .upToDate:
                Button("OK", action: onClose)
                    .buttonStyle(.borderedProminent)
                    .keyboardShortcut(.defaultAction)

            case .available(let release):
                Button("Later", action: onClose)
                    .keyboardShortcut(.cancelAction)
                Button(canReplaceInPlace ? "Update & Relaunch" : "Download DMG") {
                    state.installUpdate(release)
                }
                .buttonStyle(.borderedProminent)
                .disabled(state.isBuildBusy || !state.runningGameIDs.isEmpty)

            case .downloading:
                Button("Cancel") {
                    state.cancelUpdate()
                }
                .keyboardShortcut(.cancelAction)

            case .installing:
                EmptyView()

            case .readyToOpenDMG(_, let dmgURL, _):
                Button("Reveal in Finder") {
                    NSWorkspace.shared.activateFileViewerSelecting([dmgURL])
                }
                Button("Open DMG") {
                    NSWorkspace.shared.open(dmgURL)
                }
                Button("Done", action: onClose)
                    .buttonStyle(.borderedProminent)

            case .failed:
                Button("Close", action: onClose)
                    .keyboardShortcut(.cancelAction)
                Button("Try Again") {
                    state.checkForUpdates(userInitiated: true)
                }
                .buttonStyle(.borderedProminent)
            }
        }
    }
}
