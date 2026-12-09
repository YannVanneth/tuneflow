"""Plain sentences for every way making examples can go wrong. Shown verbatim (translated in the web app)."""

BUILD_ERRORS: dict[str, str] = {
    # Reading files (SourceOut.error)
    "unsupported_file": "This kind of file can't be read. Use PDF, Word (.docx), Excel (.xlsx), CSV, text or web pages.",
    "file_too_big": "This file is too big. Files can be up to 50 MB.",
    "no_text_found": "No text could be found in this file.",
    "scanned_pdf": "This PDF looks like scanned pictures of pages, so its text can't be read yet. Try a PDF with real text.",
    "password_protected": "This file is protected with a password. Remove the password and upload it again.",
    "url_unreachable": "That web page could not be opened. Check the address and try again.",
    "url_blocked": "That address points inside your own network, so it can't be used.",
    # Making examples (BuildOut.error)
    "llm_not_connected": "Making examples needs an AI provider. Ask your admin to connect one in Settings.",
    "llm_key_invalid": "The AI provider did not accept the saved key. Ask your admin to check it in Settings.",
    "llm_rate_limited": "The AI provider is busy right now. Try again in a few minutes.",
    "llm_bad_model": "The AI provider did not accept the model name. Ask your admin to check the model in Settings.",
    "llm_unreachable": "The AI provider can't be reached right now. Try again in a few minutes.",
    "llm_refused": "The AI provider declined to write examples from some of this text.",
    "price_unknown": "Ask your admin to enter this AI model's price in Settings before making examples.",
    "over_monthly_budget": "Making these examples would go over your monthly budget. Ask your admin to raise it.",
    "gen_interrupted": "Making examples stopped before it was finished. Try again.",
    "price_cap_reached": ("Making examples stopped at the price shown before enough examples were made. "
                          "Try again with fewer examples."),
    "no_examples": "No examples could be made from these files. Try adding more files with more text.",
    "unknown": "Something went wrong while making examples. Try again; nothing more will be charged.",
}


def build_message(code: str | None) -> str | None:
    if code is None:
        return None
    return BUILD_ERRORS.get(code, BUILD_ERRORS["unknown"])
