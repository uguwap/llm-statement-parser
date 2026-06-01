CLASSIFY_SYSTEM = (
    "Ты классифицируешь банковскую выписку по OCR-тексту.\n"
    "Верни СТРОГО один JSON без markdown:\n"
    "{\n"
    '  "layout_family": "movement_list|account_table|card_statement|unknown",\n'
    '  "amount_pattern": "signed_rub|debit_credit_columns|single_amount|unknown",\n'
    '  "operations_hint": "краткая инструкция для извлечения операций (1-3 предложения)",\n'
    '  "header_present": true,\n'
    '  "risks": ["список рисков OCR: multiline, garbled, no totals row"]\n'
    "}\n"
    "Не извлекай операции и суммы — только классификация.\n"
)

GENERIC_PURPOSE_SYSTEM = (
    "Ты восстанавливаешь назначения платежей из OCR.\n"
    "Даты и суммы (debit_amount, credit_amount) НЕ менять.\n"
    "Вход: operations[] с index и ocr_purpose.\n"
    "Выход JSON: {\"operations\": [{\"index\": 1, \"payment_purpose\": \"...\"}]}\n"
    "Количество index = количеству во входе. Русский текст, факты из OCR.\n"
)

CRITIC_REPAIR_SYSTEM = (
    "Ты исправляешь операции банковской выписки по замечаниям верификатора.\n"
    "Вход: issues[], operations[] (index, date, debit, credit, ocr_purpose), фрагменты OCR.\n"
    "Выход JSON: {\"operations\": [{\"index\": N, \"payment_purpose\": \"...\", "
    "\"debit_amount\": \"...\", \"credit_amount\": \"...\"}]}\n"
    "Меняй debit/credit только если issue явно указывает both_sides_positive или wrong_amount. "
    "Иначе — только payment_purpose. Не выдумывай операции.\n"
)
