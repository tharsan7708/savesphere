(() => {
  const modal = document.querySelector('[data-modal]');
  const openButton = document.querySelector('[data-open-modal]');
  const closeButton = document.querySelector('[data-close-modal]');
  if (modal && openButton) {
    openButton.addEventListener('click', () => { modal.hidden = false; });
    closeButton?.addEventListener('click', () => { modal.hidden = true; });
    modal.addEventListener('click', (event) => { if (event.target === modal) modal.hidden = true; });
    document.addEventListener('keydown', (event) => { if (event.key === 'Escape') modal.hidden = true; });
  }

  const form = document.getElementById('transactionForm');
  if (form) {
    const typeInputs = form.querySelectorAll('input[name="transaction_type"]');
    const categoryField = form.querySelector('.category-field');
    const categorySelect = form.querySelector('select[name="category"]');
    const description = form.querySelector('textarea[name="description"]');
    const hint = form.querySelector('[data-description-hint]');

    const updateFields = () => {
      const selected = form.querySelector('input[name="transaction_type"]:checked')?.value;
      const isSavings = selected === 'Savings';
      categoryField.hidden = !isSavings;
      categorySelect.required = isSavings;
      description.required = !isSavings;
      description.placeholder = isSavings ? 'Optional note about this saving...' : 'What was this expense for?';
      hint.textContent = isSavings ? 'Optional' : 'Required for expenses';
    };
    typeInputs.forEach(input => input.addEventListener('change', updateFields));
    updateFields();
  }
})();