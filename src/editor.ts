// One editor for everything: script text and audio pills (Tiptap on ProseMirror).
import { Editor, Mark, mergeAttributes } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import TextAlign from "@tiptap/extension-text-align";
import { TextStyle, Color, FontSize } from "@tiptap/extension-text-style";
import Placeholder from "@tiptap/extension-placeholder";
import CharacterCount from "@tiptap/extension-character-count";
import { Clip } from "./clip";

declare module "@tiptap/core" {
  interface Commands<ReturnType> {
    comment: {
      setComment: (id: string) => ReturnType;
      unsetCommentById: (id: string) => ReturnType;
    };
  }
}

/** Comment anchor: a mark carrying the comment id. Text edits remap it automatically. */
export const CommentMark = Mark.create({
  name: "comment",
  inclusive: false,
  excludes: "",
  addAttributes() {
    return {
      id: {
        default: null,
        parseHTML: (el) => el.getAttribute("data-comment"),
        renderHTML: (a) => ({ "data-comment": a.id }),
      },
    };
  },
  parseHTML() {
    return [{ tag: "span[data-comment]" }];
  },
  renderHTML({ HTMLAttributes }) {
    return ["span", mergeAttributes({ class: "commentAnchor" }, HTMLAttributes), 0];
  },
  addCommands() {
    return {
      setComment:
        (id) =>
        ({ commands }) =>
          commands.setMark(this.name, { id }),
      unsetCommentById:
        (id) =>
        ({ tr, state, dispatch }) => {
          const type = state.schema.marks.comment;
          state.doc.descendants((node, pos) => {
            node.marks.forEach((m) => {
              if (m.type === type && m.attrs.id === id)
                tr.removeMark(pos, pos + node.nodeSize, m);
            });
          });
          if (dispatch) dispatch(tr);
          return true;
        },
    };
  },
});

export function createEditor(el: HTMLElement, onUpdate: () => void, onSelection: () => void) {
  return new Editor({
    element: el,
    extensions: [
      StarterKit.configure({
        heading: { levels: [1, 2, 3, 4] },
        link: { openOnClick: false, autolink: true },
        codeBlock: false,
        code: false,
      }),
      TextAlign.configure({ types: ["heading", "paragraph"] }),
      TextStyle,
      Color,
      FontSize,
      Placeholder.configure({ placeholder: "Start writing, or drop a script file here…" }),
      CharacterCount,
      CommentMark,
      Clip,
    ],
    editorProps: {
      attributes: { class: "prose", spellcheck: "true" },
      // passages dragged from the recordings panel arrive as clips
      handleDrop(view, event) {
        const raw = event.dataTransfer?.getData("application/x-scripttopod-clip");
        if (!raw) return false;
        const at = view.posAtCoords({ left: event.clientX, top: event.clientY });
        if (!at) return false;
        event.preventDefault();
        const node = view.state.schema.nodes.clip.create(JSON.parse(raw));
        const tr = view.state.tr.insert(at.pos, [node, view.state.schema.text(" ")]);
        view.dispatch(tr);
        view.focus();
        return true;
      },
    },
    onUpdate,
    onSelectionUpdate: onSelection,
    onTransaction: onSelection,
  });
}
