import AppKit
import NxNativeCore
import SwiftUI

struct AppUpdateSheetView: View {
    @Bindable var state: AppState
    let onClose: () -> Void

    /// Built from our fork (quarrel07/nxnative): updates come from the checkout, not seedds' releases.
    private var isFork: Bool { ForkUpdater.fork() != nil }

    private var canReplaceInPlace: Bool {
        AppUpdater.canReplaceInPlace(appURL: Bundle.main.bundleURL).ok
    }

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

            Spacer(minLength: 0)

            footer
        }
        .padding(20)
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
                    Text(isFork ? release.version : "Version \(release.version) is available")
                        .font(.subheadline.weight(.semibold))
                    if let size = release.sizeBytes, size > 0 {
                        Text("(\(ByteCountFormatter.string(fromByteCount: size, countStyle: .file)))")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }

                Text(isFork
                     ? "Updating rebases our patches (fork-release) onto upstream and builds NxNative.app from the result. If upstream changed the same code, nothing is changed and the update stops."
                     : "Updating NxNative.app also brings in the latest built-in nxnative build files so Rebuild Outdated can refresh your games.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)

                if isFork, !release.notes.isEmpty {
                    ScrollView {
                        Text(release.notes)
                            .font(.caption.monospaced())
                            .textSelection(.enabled)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    // A set height (one line of caption per commit, at most 10 shown before scrolling) so the sheet grows to fit the list.
                    .frame(height: min(10, CGFloat(release.notes.split(separator: "\n").count)) * 16 + 6)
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
