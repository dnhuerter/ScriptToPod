// Script import: DOCX, Markdown, TXT, HTML -> clean HTML for the editor.
import mammoth from "mammoth";
import { marked } from "marked";

export interface Imported {
  title: string;
  html: string;
}

const esc = (s: string) =>
  s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

const baseName = (name: string) => name.replace(/\.[^.]+$/, "").replace(/[_]+/g, " ").trim();

export async function importFile(file: File): Promise<Imported> {
  const ext = file.name.split(".").pop()?.toLowerCase() || "";
  let html: string;
  if (ext === "docx") {
    const res = await mammoth.convertToHtml(
      { arrayBuffer: await file.arrayBuffer() },
      {
        styleMap: [
          "p[style-name='Title'] => h1:fresh",
          "p[style-name='Titel'] => h1:fresh",
          "p[style-name='Subtitle'] => h2:fresh",
          "p[style-name='Untertitel'] => h2:fresh",
          "u => u",
          "strike => s",
        ],
      },
    );
    html = res.value;
  } else if (ext === "md" || ext === "markdown") {
    html = await marked.parse(await file.text());
  } else if (ext === "html" || ext === "htm") {
    html = new DOMParser().parseFromString(await file.text(), "text/html").body.innerHTML;
  } else if (ext === "txt" || ext === "text" || file.type.startsWith("text/")) {
    html = (await file.text())
      .replace(/\r\n?/g, "\n")
      .split(/\n{2,}/)
      .map((p) => `<p>${esc(p).replace(/\n/g, "<br>")}</p>`)
      .join("");
  } else {
    throw new Error(`Unsupported file type: .${ext || "?"} (use .docx, .md or .txt)`);
  }
  return normalize(html, baseName(file.name) || "Untitled script");
}

/**
 * The script title lives in its own field. A leading H1 becomes the title; remaining
 * headings shift down one level when needed, so "Heading 1" in Word = "Heading 1" here
 * (Title = h1, Heading 1 = h2, …).
 */
function normalize(html: string, fallback: string): Imported {
  const d = new DOMParser().parseFromString(html, "text/html");
  const body = d.body;
  // drop empty paragraphs at start
  while (body.firstElementChild && !body.firstElementChild.textContent?.trim() && body.firstElementChild.tagName === "P")
    body.firstElementChild.remove();
  let title = fallback;
  const first = body.firstElementChild;
  if (first?.tagName === "H1" && first.textContent?.trim()) {
    title = first.textContent.trim();
    first.remove();
  }
  if (body.querySelector("h1")) {
    for (const lvl of [3, 2, 1]) {
      body.querySelectorAll(`h${lvl}`).forEach((h) => {
        const n = d.createElement(`h${lvl + 1}`);
        n.innerHTML = h.innerHTML;
        h.replaceWith(n);
      });
    }
  }
  return { title, html: body.innerHTML };
}
