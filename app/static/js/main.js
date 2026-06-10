/* SODMon main.js – shared helpers */

/**
 * Confirm before deleting a named resource.
 * Used via onsubmit="return confirmDelete('...')" in templates.
 */
function confirmDelete(name) {
  return window.confirm('Delete "' + name + '"?\nThis cannot be undone.');
}
