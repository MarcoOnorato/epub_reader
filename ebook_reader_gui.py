import io
import fitz
import tkinter as tk
from tkinter import filedialog
from PIL import Image as PILImage, ImageTk
from ebooklib import epub, ITEM_IMAGE, ITEM_DOCUMENT, ITEM_COVER
from bs4 import BeautifulSoup
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet


def save_epub_to_pdf_buffer(epub_file):
    """
    Converts an EPUB file to a PDF buffer with images and content.

    Args:
        epub_file (str): Path to the EPUB file.

    Returns:
        io.BytesIO: PDF buffer containing the converted content.
        list: Table of contents with chapter names and page indexes.
    """
    book = epub.read_epub(epub_file)
    styles = getSampleStyleSheet()
    elements = []
    toc = []

    pdf_buffer = io.BytesIO()
    doc = SimpleDocTemplate(pdf_buffer, pagesize=A4)

    # Cover page
    for idx, item in enumerate(book.get_items_of_type(ITEM_COVER), start=1):
        image_buffer = io.BytesIO(item.content)
        elements.append(Image(image_buffer, width=400, height=600))
        elements.append(PageBreak())

    # Internal images
    images = {
        item.file_name.replace("\\", "/"): io.BytesIO(item.content)
        for item in book.get_items_of_type(ITEM_IMAGE)
    }

    # Document content
    for chapter_idx, item in enumerate(book.get_items_of_type(ITEM_DOCUMENT), start=1):
        soup = BeautifulSoup(item.get_body_content(), 'html.parser')
        for tag in soup.find_all(['h1', 'h2']):
            elements.append(Paragraph(tag.get_text(), styles['Heading1' if tag.name == 'h1' else 'Heading2']))
            elements.append(Spacer(1, 12))
            toc.append((tag.get_text(), chapter_idx))
        for p in soup.find_all('p'):
            text = p.get_text().strip()
            if text:
                elements.append(Paragraph(text, styles['Normal']))
                elements.append(Spacer(1, 6))
        for img_tag in soup.find_all('img'):
            src = img_tag.get('src')
            if src:
                src = src.replace("\\", "/")
                if src in images:
                    elements.append(Image(images[src], width=400, preserveAspectRatio=True))
                    elements.append(Spacer(1, 12))
        elements.append(PageBreak())

    doc.build(elements)
    pdf_buffer.seek(0)
    return pdf_buffer, toc


class CyberPDFViewer:
    """
    A class that implements a PDF viewer with a cyberpunk-style interface for navigating through ePub
    files converted into PDFs. Provides functionalities such as zoom, page navigation, and Table of Contents.
    """

    def __init__(self, root):
        """
        Initializes the CyberPDFViewer GUI and sets up the components.

        Args:
            root (tk.Tk): The root Tkinter window.
        """
        self.root = root
        self.doc = None
        self.page_number = 0
        self.zoom = 1.0
        self.toc = []

        # Cyberpunk theme colors
        self.bg_color = "#210b4b"
        self.fg_color = "#ff3d94"
        self.canvas_bg = "#210b4b"

        self.root.title("CyberPDF Viewer")
        self.root.geometry("1400x900")
        self.root.configure(bg=self.bg_color)

        # Top frame with open button and page entry
        self.top_frame = tk.Frame(root, bg=self.bg_color)
        self.top_frame.pack(side="top", fill="x")

        self.open_btn = tk.Button(
            self.top_frame, text="Open EPUB", bg=self.bg_color, fg=self.fg_color,
            font=("Courier", 11), relief="raised", bd=2, highlightthickness=1,
            command=self.open_epub
        )
        self.open_btn.pack(side="left", padx=10, pady=5)

        self.page_entry = tk.Entry(
            self.top_frame, width=5, bg="#222233", fg=self.fg_color, insertbackground=self.fg_color
        )
        self.page_entry.pack(side="left", padx=5)
        self.page_entry.bind("<Return>", lambda e: self.goto_entry_page())

        self.goto_btn = tk.Button(
            self.top_frame, text="Go", bg=self.bg_color, fg=self.fg_color,
            font=("Courier", 10), relief="flat", command=self.goto_entry_page
        )
        self.goto_btn.pack(side="left", padx=5)

        self.page_label = tk.Label(self.top_frame, text="0 / 0", bg=self.bg_color, fg=self.fg_color, font=("Courier", 10))
        self.page_label.pack(side="left", padx=5)

        # Main frame
        self.main_frame = tk.Frame(root, bg=self.bg_color)
        self.main_frame.pack(fill="both", expand=True)

        # Table of contents (TOC) on the left
        self.toc_frame = tk.Frame(self.main_frame, width=250, bg=self.bg_color)
        self.toc_frame.pack(side="left", fill="y")
        self.toc_canvas = tk.Canvas(self.toc_frame, bg=self.bg_color, highlightthickness=0)
        self.toc_scroll = tk.Scrollbar(self.toc_frame, orient="vertical", command=self.toc_canvas.yview)
        self.toc_scroll.pack(side="right", fill="y")
        self.toc_canvas.pack(side="left", fill="both", expand=True)
        self.toc_canvas.configure(yscrollcommand=self.toc_scroll.set)
        self.toc_inner = tk.Frame(self.toc_canvas, bg=self.bg_color)
        self.toc_canvas.create_window((0, 0), window=self.toc_inner, anchor="nw")
        self.toc_inner.bind("<Configure>", lambda e: self.toc_canvas.configure(scrollregion=self.toc_canvas.bbox("all")))

        # Main canvas for PDF rendering
        self.canvas_frame = tk.Frame(self.main_frame, bg=self.bg_color)
        self.canvas_frame.pack(side="left", fill="both", expand=True)
        self.v_scroll = tk.Scrollbar(self.canvas_frame, orient="vertical")
        self.v_scroll.pack(side="right", fill="y")
        self.h_scroll = tk.Scrollbar(self.canvas_frame, orient="horizontal")
        self.h_scroll.pack(side="bottom", fill="x")

        self.canvas = tk.Canvas(
            self.canvas_frame, yscrollcommand=self.v_scroll.set,
            xscrollcommand=self.h_scroll.set, bg=self.canvas_bg
        )
        self.canvas.pack(fill="both", expand=True)
        self.v_scroll.config(command=self.canvas.yview)
        self.h_scroll.config(command=self.canvas.xview)

        # Keybindings for navigation
        root.bind("<Left>", self.prev_page)
        root.bind("<Right>", self.next_page)
        self.canvas.bind("<MouseWheel>", self.mouse_wheel_zoom)  # Zoom with mouse wheel
        self.canvas.bind("<Button-4>", lambda e: self.mouse_wheel_zoom(e, up=True))  # Linux scroll up
        self.canvas.bind("<Button-5>", lambda e: self.mouse_wheel_zoom(e, up=False))  # Linux scroll down
        self.canvas.bind("<Configure>", self.display_page)
        self.canvas.bind("<B2-Motion>", self.middle_drag_scroll)  # Scroll with middle mouse button

        self._last_y = 0
        self._last_x = 0

        # Forward and backward arrow buttons
        self.left_arrow = tk.Button(self.canvas_frame, text="◀", bg=self.bg_color, fg=self.fg_color,
                                    font=("Courier", 20), relief="flat", command=self.prev_page)
        self.left_arrow.place(relx=0, rely=0.5, anchor="w")
        self.right_arrow = tk.Button(self.canvas_frame, text="▶", bg=self.bg_color, fg=self.fg_color,
                                     font=("Courier", 20), relief="flat", command=self.next_page)
        self.right_arrow.place(relx=1, rely=0.5, anchor="e")

        self.tk_img = None

    def open_epub(self):
        """
        Opens an EPUB file using a file dialog and converts it to a PDF buffer.

        Calls the function to save the EPUB as a PDF and loads it into the viewer.
        """
        file_path = filedialog.askopenfilename(filetypes=[("EPUB files", "*.epub")])
        if not file_path:
            return
        pdf_buffer, toc = save_epub_to_pdf_buffer(file_path)
        self.load_pdf(pdf_buffer, toc)

    def load_pdf(self, pdf_buffer, toc):
        """
        Loads the PDF document from the given buffer and updates the table of contents.

        Args:
            pdf_buffer (io.BytesIO): The PDF buffer.
            toc (list): The table of contents with chapter titles and page indices.
        """
        self.doc = fitz.open(stream=pdf_buffer.read(), filetype="pdf")
        self.toc = toc
        self.page_number = 0
        self.zoom = 1.0
        self.render_toc()
        self.display_page()

    def render_toc(self):
        """
        Renders the table of contents (TOC) on the left panel.
        """
        for widget in self.toc_inner.winfo_children():
            widget.destroy()
            tk.Label(self.toc_inner, text="Table of Contents", font=("Courier", 12, "bold"),
                 fg=self.fg_color, bg=self.bg_color).pack(pady=5)
        for title, page_idx in self.toc:
            btn = tk.Button(self.toc_inner, text=title, anchor="w", fg=self.fg_color, bg=self.bg_color,
                            font=("Courier", 10), relief="flat",
                            command=lambda idx=page_idx-1: self.goto_page(idx))
            btn.pack(fill="x", padx=5, pady=2)

    def render_page_image(self):
        """
        Renders the current page as an image to be displayed on the canvas.

        Returns:
            PIL.Image: The image of the current page.
        """
        if not self.doc:
            return None
        page = self.doc.load_page(self.page_number)
        canvas_width = max(self.canvas.winfo_width(), 1)
        canvas_height = max(self.canvas.winfo_height(), 1)
        pix = page.get_pixmap(matrix=fitz.Matrix(1, 1))
        scale_x = canvas_width / pix.width
        scale_y = canvas_height / pix.height
        scale = min(scale_x, scale_y) * self.zoom
        pix_scaled = page.get_pixmap(matrix=fitz.Matrix(scale, scale))
        img = PILImage.frombytes("RGB", [pix_scaled.width, pix_scaled.height], pix_scaled.samples)
        return img

    def display_page(self, event=None):
        """
        Displays the current page on the canvas.

        Args:
            event (tk.Event, optional): Event passed from the Tkinter binding (default is None).
        """
        img = self.render_page_image()
        if img is None:
            return
        self.tk_img = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.tk_img, anchor="nw")
        self.canvas.config(scrollregion=(0, 0, img.width, img.height))
        if self.doc:
            self.page_label.config(text=f"{self.page_number + 1} / {len(self.doc)}")
            self.root.title(f"CyberPDF Viewer - Page {self.page_number + 1}/{len(self.doc)}")

    def next_page(self, event=None):
        """
        Navigates to the next page in the document.

        Args:
            event (tk.Event, optional): Event passed from the Tkinter binding (default is None).
        """
        if self.doc and self.page_number < len(self.doc) - 1:
            self.page_number += 1
            self.display_page()

    def prev_page(self, event=None):
        """
        Navigates to the previous page in the document.

        Args:
            event (tk.Event, optional): Event passed from the Tkinter binding (default is None).
        """
        if self.doc and self.page_number > 0:
            self.page_number -= 1
            self.display_page()

    def goto_page(self, idx):
        """
        Navigates to a specific page in the document based on the index.

        Args:
            idx (int): The page index to navigate to (0-based).
        """
        if self.doc and 0 <= idx < len(self.doc):
            self.page_number = idx
            self.display_page()

    def goto_entry_page(self):
        """
        Navigates to the page number entered in the page entry field.
        """
        try:
            idx = int(self.page_entry.get()) - 1
            self.goto_page(idx)
        except ValueError:
            pass

    def mouse_wheel_zoom(self, event, up=None):
        """
        Zooms the page in or out using the mouse wheel.

        Args:
            event (tk.Event): The mouse wheel event.
            up (bool, optional): Whether the zoom is up or down (default is None).
        """
        if not self.doc:
            return
        if up is None:
            if event.delta > 0:
                up = True
            else:
                up = False
        factor = 1.1 if up else 0.9
        self.zoom *= factor
        self.display_page()

    def middle_drag_scroll(self, event):
        """
        Allows scrolling with the middle mouse button (drag).

        Args:
            event (tk.Event): The mouse motion event.
        """
        dy = self._last_y - event.y
        dx = self._last_x - event.x
        self.canvas.yview_scroll(int(dy * 0.3), "units")  # smooth vertical scroll
        self.canvas.xview_scroll(int(dx * 0.3), "units")  # smooth horizontal scroll
        self._last_y = event.y
        self._last_x = event.x


# --- Starting the GUI ---
if __name__ == "__main__":
    root = tk.Tk()
    viewer = CyberPDFViewer(root)
    root.mainloop()

