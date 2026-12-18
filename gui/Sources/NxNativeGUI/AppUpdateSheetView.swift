import AppKit
import NxNativeCore
import SwiftUI

struct AppUpdateSheetView: View {
    @Bindable var state: AppState
    let onClose: () -> Void

    /// Built from our fork (quarrel07/nxnative): updates come from the checkout, not seedds' releases.
    var isFork: Bool = ForkUpdater.fork() != nil
    var canReplaceInPlace: Bool = AppUpdater.canReplaceInPlace(appURL: Bundle.main.bundleURL).ok

    // Laid out like the standard macOS app update window (Sparkle's): the app's icon on the left; title, question, the
    // release notes in a bordered box that scrolls, and the buttons on the right.
    var body: some View {
        HStack(alignment: .top, spacing: 16) {
            Image(nsImage: NSApplication.shared.applicationIconImage)
                .resizable()
                .frame(width: 64, height: 64)
            VStack(alignment: .leading, spacing: 12) {
                if state.updateStatus.availableRelease == nil {
                    Text(stateTitle).font(.headline)
                }
                content
                    .frame(maxWidth: .infinity, alignment: .leading)
                footer
                    .padding(.top, 4)
            }
        }
        .padding(20)
        // The sheet takes its height from what it shows, so nothing is cut off at the top or bottom.
        .fixedSize(horizontal: false, vertical: true)
    }

    /// The headline for every state but an available update (which has its own).
    private var stateTitle: String {
        switch state.updateStatus {
        case .upToDate: return "You're up to date!"
        case .failed: return "Update failed"
        default: return "Software Update"
        }
    }

    @ViewBuilder
    private var content: some View {
        switch state.updateStatus {
        case .idle:
            Text(isFork ? (state.updateCheckIsUpstream ? "Check upstream nxnative for changes to bring into our fork." : "Check our fork for changes this NxNative.app was not built with.") : "Check GitHub Releases for the latest version of NxNative.app.")
                .font(.subheadline)
                .foregroundStyle(.secondary)

        case .checking:
            HStack(spacing: 10) {
                ProgressView().controlSize(.small)
                Text(isFork ? (state.updateCheckIsUpstream ? "Checking upstream nxnative for new commits…" : "Checking our fork for new commits…") : "Checking GitHub Releases for a newer NxNative.app…")
                    .font(.subheadline)
            }

        case .upToDate(let current):
            HStack(spacing: 8) {
                Image(systemName: "checkmark.circle.fill")
                    .foregroundStyle(.green)
                Text(!isFork ? "NxNative \(current) is the newest version available."
                     : state.updateCheckIsUpstream ? "Our fork has every upstream nxnative change."
                     : "NxNative \(current) has every change in our fork. Upstream changes are checked only from nxnative › Check for Upstream Changes….")
                    .font(.subheadline)
                    .fixedSize(horizontal: false, vertical: true)
            }

        case .available(let release):
            VStack(alignment: .leading, spacing: 10) {
                Text("A new version of NxNative is available!")
                    .font(.headline)
                Text(isFork
                     ? "\(release.version.prefix(1).uppercased() + release.version.dropFirst()) (installed: \(state.currentAppVersion)). Would you like to install it now?"
                     : "NxNative \(release.version) is now available (installed: \(state.currentAppVersion)). Would you like to install it now?")
                    .font(.callout)
                    .fixedSize(horizontal: false, vertical: true)

                if isFork, !release.notes.isEmpty {
                    Text("Release Notes:")
                        .font(.callout.weight(.semibold))
                        .padding(.top, 4)
                    ScrollView { commitList(release.notes.split(separator: "\n").map(String.init)) }
                        .frame(height: 220)
                        .background(Color(nsColor: .textBackgroundColor))
                        .overlay(Rectangle().strokeBorder(Color(nsColor: .separatorColor)))
                }

                Text(isFork
                     ? (release.tagName == ForkUpdater.upstreamTag
                        ? "Installing puts our changes on top of upstream's, builds NxNative.app and relaunches it. If upstream changed the same code as one of our changes, nothing is changed and the update stops. Games keep running as they are until each is rebuilt."
                        : "Installing builds NxNative.app from our fork as it is and relaunches it. Upstream's changes are not brought in.")
                     : "Updating NxNative.app also brings in the latest built-in nxnative build files so Rebuild Outdated can refresh your games.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .fixedSize(horizontal: false, vertical: true)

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
                Button(isFork ? (release.tagName == ForkUpdater.upstreamTag ? "Compare on GitHub" : "Commits on GitHub") : "Release Notes") {
                    NSWorkspace.shared.open(release.htmlURL)
                }
            }

            Spacer()

            switch state.updateStatus {
            case .idle:
                Button("Close", action: onClose)
                    .keyboardShortcut(.cancelAction)
                Button("Check Now") {
                    state.checkForUpdates(userInitiated: true, upstream: state.updateCheckIsUpstream)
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
                Button("Remind Me Later", action: onClose)
                    .keyboardShortcut(.cancelAction)
                Button(canReplaceInPlace ? "Install Update" : "Download DMG") {
                    state.installUpdate(release)
                }
                .buttonStyle(.borderedProminent)
                .keyboardShortcut(.defaultAction)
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
                    state.checkForUpdates(userInitiated: true, upstream: state.updateCheckIsUpstream)
                }
                .buttonStyle(.borderedProminent)
            }
        }
    }
}
