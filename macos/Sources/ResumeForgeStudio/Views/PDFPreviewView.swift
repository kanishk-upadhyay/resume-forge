import SwiftUI
import PDFKit

public struct PDFPreviewView: NSViewRepresentable {
    public let pdfPath: String?

    public init(pdfPath: String?) {
        self.pdfPath = pdfPath
    }

    public func makeCoordinator() -> Coordinator {
        Coordinator()
    }

    public func makeNSView(context: Context) -> PDFView {
        let pdfView = PDFView()
        pdfView.autoScales = true
        pdfView.displayMode = .singlePage
        pdfView.displaysPageBreaks = true
        pdfView.backgroundColor = NSColor(calibratedWhite: 0.12, alpha: 1.0)
        loadDocument(into: pdfView, coordinator: context.coordinator)
        return pdfView
    }

    public func updateNSView(_ nsView: PDFView, context: Context) {
        loadDocument(into: nsView, coordinator: context.coordinator)
    }

    private func loadDocument(into pdfView: PDFView, coordinator: Coordinator) {
        guard let path = pdfPath, !path.isEmpty, FileManager.default.fileExists(atPath: path) else {
            pdfView.document = nil
            coordinator.lastPath = nil
            coordinator.lastModDate = nil
            return
        }
        let attrs = try? FileManager.default.attributesOfItem(atPath: path)
        let modDate = attrs?[.modificationDate] as? Date
        if coordinator.lastPath != path || coordinator.lastModDate != modDate || pdfView.document == nil {
            pdfView.document = PDFDocument(url: URL(fileURLWithPath: path))
            coordinator.lastPath = path
            coordinator.lastModDate = modDate
        }
    }

    public class Coordinator {
        var lastPath: String?
        var lastModDate: Date?
    }
}
