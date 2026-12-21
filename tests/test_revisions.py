import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from blog_pipeline.publishing.build_integration_page import desk_file, load_revisions


class ArticleRevisionTests(unittest.TestCase):
    def test_rejects_conflicting_or_unsafe_replacements(self):
        article = load_revisions()[0]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "revisions.json"
            for records in ([article, article], [dict(article, changes=[["before", "<img>"]])],
                            [dict(article, changes=[["before", "[##_Image|example_##]"]])]):
                path.write_text(json.dumps(records), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_revisions(path)

    @unittest.skipUnless(shutil.which("node"), "requires Node.js")
    def test_only_known_paragraphs_change_and_repeat_is_safe(self):
        script = desk_file("revisions.js") + r"""
const assert = require('node:assert/strict');
const posts = JSON.parse(require('node:fs').readFileSync(0,'utf8'));
assert.deepEqual(posts.filter(p => p.illustration).map(p => p.id).sort((a,b) => a-b),
  [110,111,112,114,115,117,118,119,120,124,125,128,195]);
for (const record of posts) {
  const {illustration, ...post} = record;
  const ad = '<figure data-ad-vendor="adfit"></figure>';
  const body = side => '<article class="' + post.article + '">' +
    '[##_Image|example_##]'.repeat(post.images) + '<table></table>'.repeat(post.tables) +
    '<pre><code>sample</code></pre>'.repeat(post.code) +
    '<img src="example.png">'.repeat(post.externalImages || 0) +
    ad.repeat(post.ads ?? 1) + '<p>유지할 문단</p>' +
    post.changes.map(pair => '<p class="lead">' + pair[side] + '</p>').join('') +
    '</article>';
  const original = body(0);
  if (illustration) {
    const updated = reviseArticle(original, record);
    assert.equal(reviseArticle(updated,record),updated);
    assert.equal(reviseArticle(body(1),record),updated);
    assert.equal(updated.replace(/\n<figure style="margin:24px 0">.*?<\/figure>/,''),body(1));
    assert.ok(updated.includes(post.changes[0][1] + '</p>\n<figure'));
    assert.ok(updated.includes('src="' + illustration.url + '" alt="' + illustration.alt + '"'));
    assert.throws(() => reviseArticle(updated.replace(illustration.url,'unrelated.webp'),record));
    assert.throws(() => reviseArticle(updated + '<img src="' + illustration.url + '">',record));
  }
  assert.equal(reviseArticle(original,post),body(1));
  const slot = '<div class="ad-slot">&nbsp;</div>';
  const empty = original.replace('<figure data-ad-vendor="adfit"></figure>', slot);
  if ([150,155,158,159,160,161,162,163,164,168,169,170,171].includes(post.id)) {
    const restored = reviseArticle(empty,post);
    assert.equal(restored,body(1).replace('<figure data-ad-vendor="adfit"></figure>',
      '<div class="ad-slot">' + post.slotMarkup + '</div>'));
    assert.equal(reviseArticle(restored,post),restored);
    assert.throws(() => reviseArticle(empty.replace(slot,slot + slot),post));
    assert.throws(() => reviseArticle(original.replace('</article>',slot + '</article>'),post));
  } else if (post.ads !== 0) {
    assert.throws(() => reviseArticle(empty,post));
  }
  const widget = '<ins class="kakao_ad_area" data-ad-unit="sample"></ins>';
  assert.equal(reviseArticle(original.replace(ad,widget),post),body(1).replace(ad,widget));
  assert.throws(() => reviseArticle(original.replace('</article>',widget + '</article>'),post));
  const reopened = original.replaceAll('<strong>','<b>').replaceAll('</strong>','</b>')
    .replaceAll('<em>','<i>').replaceAll('</em>','</i>').replaceAll('·','&middot;');
  assert.equal(reviseArticle(reopened,post),body(1));
  assert.equal(reviseArticle(body(1),post),body(1));
  assert.throws(() => reviseArticle(original.replace(post.changes[0][0],'new edit'),post));
  if (post.images) assert.throws(() => reviseArticle(original.replace('[##_Image|example_##]',''),post));
  assert.throws(() => reviseArticle(original.replace('</article>','<img></article>'),post));
  if (post.ads !== 0) assert.throws(() => reviseArticle(original.replace('adfit',''),post));
  assert.throws(() => reviseArticle(original.replace('</article>',ad + '</article>'),post));
  assert.throws(() => reviseArticle(original.replace('</article>','<p>' + post.changes[0][0] + '</p></article>'),post));
}
"""
        subprocess.run(["node", "-e", script], input=json.dumps(load_revisions()), text=True, check=True)
