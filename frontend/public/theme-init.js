// Apply the saved theme before first paint to avoid a flash of the wrong theme.
try {
  var t = localStorage.getItem('theme')
  if (t === 'light' || (!t && matchMedia('(prefers-color-scheme: light)').matches)) {
    document.documentElement.classList.add('light')
  }
} catch (e) {}
