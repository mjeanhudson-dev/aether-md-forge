// Aether MD Forge: SwiftUI reference for a macOS / iPadOS port.
// Mirrors the desktop app's 3-pane layout and uses system semantic colors, not hex.
import SwiftUI
import UniformTypeIdentifiers

struct DroppedFile: Identifiable, Hashable {
    let id = UUID()
    let url: URL
    var name: String { url.lastPathComponent }
}

struct AetherMDForgeView: View {
    @State private var files: [DroppedFile] = []
    @State private var markdown = ""
    @State private var preset = "AI Intake"
    @State private var scrubSecrets = true
    @State private var selection: DroppedFile?

    private let presets = ["AI Intake", "Sprint Spec", "Executive", "Obsidian"]
    private let maxFiles = 10

    var body: some View {
        NavigationSplitView {
            List(selection: $selection) {
                if files.isEmpty {
                    ContentUnavailableView("Drop up to 10 files",
                                           systemImage: "square.and.arrow.down",
                                           description: Text("md, py, js, json, csv, sql, sqlite3"))
                } else {
                    ForEach(files) { file in
                        Label(file.name, systemImage: "doc.text").tag(file)
                    }
                    .onDelete { files.remove(atOffsets: $0) }
                }
            }
            .dropDestination(for: URL.self) { urls, _ in
                files = Array((files + urls.map(DroppedFile.init)).prefix(maxFiles))
                return true
            }
            .navigationTitle("Aether MD Forge")
        } detail: {
            TextEditor(text: $markdown)
                .font(.system(.body, design: .monospaced))
                .scrollContentBackground(.hidden)
                .background(Color(.systemBackground))
        }
        .inspector(isPresented: .constant(true)) {
            Form {
                Picker("Preset", selection: $preset) {
                    ForEach(presets, id: \.self, content: Text.init)
                }
                Toggle("Scrub secrets", isOn: $scrubSecrets)
                Button("Forge Markdown", systemImage: "wand.and.stars") { /* call the forge CLI or engine */ }
                    .buttonStyle(.borderedProminent)
                    .disabled(files.isEmpty)
                Divider()
                Text("\(markdown.count / 4) est. tokens").foregroundStyle(.secondary)
            }
            .padding()
        }
        .toolbar {
            ToolbarItem { Button("Copy", systemImage: "doc.on.doc") { } .disabled(markdown.isEmpty) }
        }
    }
}

#Preview { AetherMDForgeView() }
