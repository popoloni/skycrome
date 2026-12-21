/* Served with the Python catalogues as an argument by skymobile.host. */
(function (config) {
  'use strict';
  let {language, languages, messages, templates} = config;
  const rules = {};
  const format = (text, values) => text.replace(/\{([a-zA-Z_]\w*)\}/g,
    (field, key) => Object.prototype.hasOwnProperty.call(values, key) ? String(values[key]) : field);

  function translate(source, values, depth = 0) {
    if (typeof source !== 'string' || !source) return source;
    const table = messages[language];
    const hit = Object.prototype.hasOwnProperty.call(table, source);
    if (values) return format(hit ? table[source] : source, values);
    if (hit) return table[source];
    if (depth < 4 && source.length <= 2048) {
      // The engine also sends preformatted progress messages and analysis results.
      if (!rules[language]) rules[language] = templates[language].map(
        ([pattern, keys, result]) => [new RegExp(pattern), keys, result]);
      for (const [pattern, keys, result] of rules[language]) {
        const match = pattern.exec(source);
        if (!match) continue;
        const captures = Object.create(null);
        keys.forEach((key, index) => {
          const value = match[index + 1];
          captures[key] = config.nested.includes(key) ? translate(value, null, depth + 1) : value;
        });
        return format(result, captures);
      }
    }
    return source;
  }

  async function setLanguage(code) {
    if (code === language) return;
    if (!languages.some(([key]) => key === code)) throw Error(translate('Lingua non disponibile.'));
    const response = await fetch('api/language', {
      method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({code})
    });
    const data = await response.json();
    if (!response.ok || data.language !== code) {
      throw Error(translate(data.error || 'Impossibile salvare la lingua'));
    }
    language = code;
    document.documentElement.lang = code;
  }

  document.documentElement.lang = language;
  window.SkyI18n = Object.freeze({t: translate, languages, get language() {return language}, setLanguage});
})
