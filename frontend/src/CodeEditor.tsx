import { useEffect, useRef } from "react";
import * as monaco from "monaco-editor/esm/vs/editor/editor.api.js";
import "monaco-editor/esm/vs/basic-languages/python/python.contribution";
import EditorWorker from "monaco-editor/esm/vs/editor/editor.worker?worker";
(
  self as unknown as { MonacoEnvironment: { getWorker: () => Worker } }
).MonacoEnvironment = { getWorker: () => new EditorWorker() };
monaco.editor.defineTheme("patch-duel", {
  base: "vs-dark",
  inherit: true,
  rules: [
    { token: "keyword", foreground: "C3A0F0" },
    { token: "string", foreground: "B7CEA8" },
    { token: "comment", foreground: "7B7B85" },
    { token: "number", foreground: "E9BB83" },
  ],
  colors: {
    "editor.background": "#19191D",
    "editor.lineHighlightBackground": "#222227",
    "editorLineNumber.foreground": "#62626F",
    "editor.selectionBackground": "#514536",
    "editorCursor.foreground": "#F0BB75",
  },
});
export default function CodeEditor({
  source,
  onChange,
  readOnly,
}: {
  source: string;
  onChange: (value: string) => void;
  readOnly: boolean;
}) {
  const host = useRef<HTMLDivElement>(null);
  const editor = useRef<monaco.editor.IStandaloneCodeEditor | null>(null);
  const change = useRef(onChange);
  change.current = onChange;
  useEffect(() => {
    const instance = monaco.editor.create(host.current!, {
      value: source,
      language: "python",
      theme: "patch-duel",
      automaticLayout: true,
      minimap: { enabled: false },
      fontSize: 13,
      fontFamily: '"SFMono-Regular", Consolas, "Liberation Mono", monospace',
      lineHeight: 23,
      padding: { top: 20, bottom: 20 },
      scrollBeyondLastLine: false,
      readOnly,
      tabSize: 4,
      wordWrap: "off",
      accessibilitySupport: "on",
      ariaLabel: "Python submission editor",
    });
    editor.current = instance;
    const listener = instance.onDidChangeModelContent(() =>
      change.current(instance.getValue()),
    );
    return () => {
      listener.dispose();
      instance.getModel()?.dispose();
      instance.dispose();
      editor.current = null;
    };
  }, []);
  useEffect(() => {
    if (editor.current && editor.current.getValue() !== source)
      editor.current.setValue(source);
  }, [source]);
  useEffect(() => {
    editor.current?.updateOptions({ readOnly });
  }, [readOnly]);
  return (
    <div ref={host} style={{ height: "100%", minHeight: 360, width: "100%" }} />
  );
}
