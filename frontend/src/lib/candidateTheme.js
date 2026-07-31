const STORAGE_THEME = 'candidate_theme_preference';
const STORAGE_RESOLVED_THEME = 'candidate_resolved_theme';
const LEGACY_THEME_KEYS = ['redrob_theme_preference', 'redrob_candidate_theme_preference'];
const LEGACY_RESOLVED_THEME_KEYS = ['redrob_resolved_theme', 'redrob_candidate_resolved_theme'];

function migrateLegacyThemeKey(targetKey, legacyKeys) {
  if (localStorage.getItem(targetKey)) return;
  const legacyKey = legacyKeys.find((key) => localStorage.getItem(key));
  if (!legacyKey) return;
  localStorage.setItem(targetKey, localStorage.getItem(legacyKey));
}

export function migrateLegacyBrandStorage() {
  migrateLegacyThemeKey(STORAGE_THEME, LEGACY_THEME_KEYS);
  migrateLegacyThemeKey(STORAGE_RESOLVED_THEME, LEGACY_RESOLVED_THEME_KEYS);
}

export function resolveCandidateTheme(theme) {
  if (theme === 'system') {
    return window.matchMedia?.('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  }
  return theme === 'light' ? 'light' : 'dark';
}

export function applyCandidateTheme(theme) {
  migrateLegacyBrandStorage();
  const selectedTheme = theme || localStorage.getItem(STORAGE_THEME) || 'dark';
  const resolved = resolveCandidateTheme(selectedTheme);
  document.documentElement.dataset.theme = selectedTheme;
  document.documentElement.classList.toggle('theme-light', resolved === 'light');
  document.documentElement.classList.toggle('theme-dark', resolved === 'dark');
  localStorage.setItem(STORAGE_THEME, selectedTheme);
  localStorage.setItem(STORAGE_RESOLVED_THEME, resolved);
  return resolved;
}

export function getCandidateThemePreference() {
  migrateLegacyBrandStorage();
  return localStorage.getItem(STORAGE_THEME) || 'dark';
}

export function getResolvedCandidateTheme(theme) {
  migrateLegacyBrandStorage();
  return localStorage.getItem(STORAGE_RESOLVED_THEME) || resolveCandidateTheme(theme);
}
