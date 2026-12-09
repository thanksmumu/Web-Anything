function auditPublicPoiDetail() {
  const selectors = ['.poiDetailPage', '.breadCrumbNavModule', '.ant-breadcrumb', '.baseInfoModule', 'h1', '.baseInfoItem .baseInfoTitle', '.baseInfoItem .baseInfoText'];
  const geometry = {};
  selectors.forEach(selector => {
    const element = document.querySelector(selector);
    const style = getComputedStyle(element);
    geometry[selector] = {rect: element.getBoundingClientRect().toJSON(), font_family: style.fontFamily, font_size: style.fontSize, line_height: style.lineHeight, color: style.color};
  });
  const payload = {
    route: location.pathname + location.search,
    width: innerWidth,
    height: innerHeight,
    scroll_width: document.documentElement.scrollWidth,
    overflow: document.documentElement.scrollWidth > innerWidth,
    broken_images: [...document.images].filter(image => image.complete && image.naturalWidth === 0).length,
    poi_geometry: geometry,
    breadcrumb: [...document.querySelectorAll('.breadCrumbNavModule .ant-breadcrumb-link')].map(element => ({label: element.textContent, tag: element.tagName, href: element.getAttribute('href'), source_href: element.dataset.sourceHref})),
    title_to_address_delta: geometry['.baseInfoItem .baseInfoText'].rect.y - geometry.h1.rect.y,
  };
  fetch('/api/runtime-audit', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
}

addEventListener('load', auditPublicPoiDetail);
addEventListener('pageshow', event => {
  if (event.persisted) auditPublicPoiDetail();
});
