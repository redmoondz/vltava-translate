// Mirror bridge.safe_numbers. Use Unicode word boundaries for Czech and Russian.
function safeTranslation(source, result) {
  function numbers(text) {
    return (text.replace(/(\d)[, .\u00a0\u202f](?=\d{3}(?!\d))/g, '$1')
      .replaceAll(',', '.').match(/\d+(?:\.\d+)?/g) || []).join('|');
  }
  const crowns = s => (s.match(/(?:Kč|CZK|korun[\p{L}\p{N}_]*|крон[\p{L}\p{N}_]*|crowns?)(?![\p{L}\p{N}_])/giu) || []).length;
  return !!result.trim() && numbers(source) === numbers(result) &&
    (!source.includes('%') || result.includes('%')) &&
    (!crowns(source) || (crowns(source) === crowns(result) &&
      !/₽|руб(?:\.|л)|RUB|rou?bles?/iu.test(result)));
}
