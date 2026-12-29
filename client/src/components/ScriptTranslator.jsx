import { useEffect } from "react";
import { toCyrillic } from "../services/transliterate";

const TEXT_ATTRIBUTES = ["placeholder", "aria-label", "title", "alt"];
const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "TEXTAREA", "NOSCRIPT"]);
const SKIP_SELECTOR = "[data-no-translate]";

/**
 * Prikazuje tekst na stranici ćirilicom kada je `script` "cyrillic", a latinicom kada je "latin".
 * Originalni (latinični) tekst se pamti, pa se pri povratku na latinicu sve vraća bez gubitka.
 * Polja za unos (vrednosti input-a i textarea) se ne diraju, a element sa data-no-translate se preskače.
 */
export default function ScriptTranslator({ script }) {
  useEffect(() => {
    const textOriginals = new WeakMap(); // text node -> originalni tekst
    const attrOriginals = new WeakMap(); // element -> Map(ime atributa -> originalna vrednost)

    const skipNode = (element) =>
      !element || SKIP_TAGS.has(element.tagName) || Boolean(element.closest(SKIP_SELECTOR));

    const translateTextNode = (node) => {
      if (skipNode(node.parentElement)) return;
      const current = node.nodeValue;
      const stored = textOriginals.get(node);
      if (stored !== undefined && current === toCyrillic(stored)) return; // vec prevedeno
      const converted = toCyrillic(current);
      if (converted === current) return; // nema latinice (brojevi, znaci, vec cirilica)
      textOriginals.set(node, current);
      node.nodeValue = converted;
    };

    const translateAttribute = (element, name) => {
      if (skipNode(element)) return;
      let stored = attrOriginals.get(element);
      const current = element.getAttribute(name);
      if (current == null) return;
      const original = stored && stored.get(name);
      if (original !== undefined && current === toCyrillic(original)) return; // vec prevedeno
      const converted = toCyrillic(current);
      if (converted === current) return;
      if (!stored) {
        stored = new Map();
        attrOriginals.set(element, stored);
      }
      stored.set(name, current);
      element.setAttribute(name, converted);
    };

    const translateElement = (element) => {
      if (skipNode(element)) return;
      for (const name of TEXT_ATTRIBUTES) {
        if (element.hasAttribute(name)) translateAttribute(element, name);
      }
      for (const child of element.childNodes) {
        if (child.nodeType === Node.TEXT_NODE) translateTextNode(child);
        else if (child.nodeType === Node.ELEMENT_NODE) translateElement(child);
      }
    };

    const restoreAll = (root) => {
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
      let node = root;
      while (node) {
        if (node.nodeType === Node.TEXT_NODE) {
          const original = textOriginals.get(node);
          if (original !== undefined) {
            node.nodeValue = original;
            textOriginals.delete(node);
          }
        } else if (node.nodeType === Node.ELEMENT_NODE) {
          const stored = attrOriginals.get(node);
          if (stored) {
            for (const [name, value] of stored) node.setAttribute(name, value);
            stored.clear();
            attrOriginals.delete(node);
          }
        }
        node = walker.nextNode();
      }
    };

    const root = document.body;
    if (!root) return undefined;

    if (script !== "cyrillic") {
      restoreAll(root);
      return undefined;
    }

    translateElement(root);

    const observer = new MutationObserver((mutations) => {
      for (const mutation of mutations) {
        if (mutation.type === "characterData") {
          translateTextNode(mutation.target);
        } else if (mutation.type === "attributes") {
          translateAttribute(mutation.target, mutation.attributeName);
        } else if (mutation.type === "childList") {
          for (const added of mutation.addedNodes) {
            if (added.nodeType === Node.TEXT_NODE) translateTextNode(added);
            else if (added.nodeType === Node.ELEMENT_NODE) translateElement(added);
          }
        }
      }
    });
    observer.observe(root, {
      subtree: true,
      childList: true,
      characterData: true,
      attributes: true,
      attributeFilter: TEXT_ATTRIBUTES,
    });

    return () => {
      observer.disconnect();
      restoreAll(root);
    };
  }, [script]);

  return null;
}
