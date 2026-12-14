import SwiftUI

public struct MainView: View {
    @ObservedObject private var dataManager = DataManager.shared
    @State private var showingAutomationSheet = false

    public init() {}

    public var body: some View {
        NavigationSplitView {
            SidebarView()
        } content: {
            if dataManager.selectedTab == "INBOX" {
                InboxStreamView()
            } else if dataManager.selectedTab == "GITHUB" {
                GitHubRepoListView()
            } else {
                ApplicationListView()
            }
        } detail: {
            if dataManager.selectedTab == "GITHUB" {
                GitHubRepoDetailView(repo: dataManager.selectedRepo)
            } else if dataManager.selectedTab == "INBOX" {
                InboxEmailDetailView(email: dataManager.selectedInboxEmail)
            } else {
                ApplicationDetailView(app: dataManager.selectedApp)
            }
        }
        .navigationSplitViewStyle(.balanced)
        .toolbar {
            ToolbarItem(placement: .automatic) {
                Button(action: {
                    Task {
                        await dataManager.fetchApplications()
                        await dataManager.fetchInboxFeed()
                        await dataManager.fetchGitHubRepos()
                    }
                }) {
                    Label("Refresh", systemImage: "arrow.clockwise")
                }
                .keyboardShortcut("r", modifiers: .command)
                .help("Sync ledger, inbox stream, and repositories (⌘R)")
            }

            ToolbarItem(placement: .automatic) {
                Button(action: { showingAutomationSheet = true }) {
                    Label("Q&A & Sources", systemImage: "slider.horizontal.2.rectangle.and.arrow.triangle.2.circlepath")
                }
                .help("Manage Browser Autofill Q&A Bank and Job Boards")
            }

            if dataManager.selectedTab == "APPLICATIONS" {
                ToolbarItem(placement: .automatic) {
                    Button(action: {
                        withAnimation(.easeInOut(duration: 0.2)) {
                            dataManager.showInspector.toggle()
                        }
                    }) {
                        Label("ATS Inspector", systemImage: "gauge.with.needle.fill")
                            .foregroundStyle(dataManager.showInspector ? Color.purple : Color.secondary)
                    }
                    .keyboardShortcut("i", modifiers: [.command])
                    .help("Toggle ATS Match Inspector (⌘I)")
                }
            }
        }
        .sheet(isPresented: $showingAutomationSheet) {
            AutomationSettingsSheet(isPresented: $showingAutomationSheet)
        }
    }
}
