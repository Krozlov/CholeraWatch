"""
CholeraWatch RAG chatbot — CLI interface.

A terminal-based chatbot that uses the RAG pipeline with guardrails
to answer questions about cholera, flooding, and public health in Bangladesh.

Usage:
    python chatbot.py                  # interactive mode
    python chatbot.py --build-index    # rebuild the vector store, then exit
    python chatbot.py --build-index --chat   # rebuild, then chat
"""

import argparse
import logging
import sys

logger = logging.getLogger(__name__)


def build_index():
    """Build the ChromaDB vector store from source documents."""
    from src.llm.rag import build_vector_store
    print("Building vector store from sources/ directory...")
    collection = build_vector_store()
    if collection:
        print(f"✓ Indexed {collection.count()} chunks.")
    else:
        print("⚠ No documents found in sources/. Add PDFs, TXT, or MD files there.")


def interactive_chat():
    """Run the interactive chat loop."""
    from src.llm.guardrails import safe_ask

    print("=" * 60)
    print("  CholeraWatch RAG Chatbot")
    print("  Ask questions about cholera, flooding, and health in BD.")
    print("  Type 'quit' or 'exit' to leave.")
    print("=" * 60)
    print()

    while True:
        try:
            question = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break

        if not question:
            continue
        if question.lower() in ("quit", "exit", "q"):
            print("Goodbye!")
            break

        try:
            result = safe_ask(question)

            print(f"\nCholeraWatch: {result['answer']}")

            if result.get("sources"):
                print("\n  Sources:")
                for s in result["sources"][:3]:
                    print(f"    - {s['source']} (relevance: {s.get('score', 0):.2f})")

            if result.get("citation_check") and not result["citation_check"]["pass"]:
                print("  ⚠ Some claims may not be fully supported by sources.")

            if result.get("refused"):
                print("  [Refused — out of scope]")

            print()

        except Exception as e:
            print(f"\n  Error: {e}")
            print("  Make sure Ollama is running and the vector store is built.")
            print()


def main():
    parser = argparse.ArgumentParser(description="CholeraWatch RAG Chatbot")
    parser.add_argument(
        "--build-index",
        action="store_true",
        help="Build/rebuild the vector store, then exit (add --chat to chat afterwards).",
    )
    parser.add_argument("--chat", action="store_true", help="Start the chat after --build-index.")
    parser.add_argument(
        "--log-level",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=getattr(logging, args.log_level))

    if args.build_index:
        build_index()
        if not args.chat:
            print("Done. Run `python chatbot.py` to chat.")
            return

    interactive_chat()


if __name__ == "__main__":
    main()
