// Shared front-end helpers.
function refreshCaptcha() {
  const img = document.getElementById('captchaImg');
  if (img) {
    img.src = '/auth/captcha?_t=' + Date.now();
    const input = document.getElementById('captcha');
    if (input) input.value = '';
  }
}

function removeRow(btn) {
  const row = btn.closest('.dim-row, .bonus-row');
  if (row) row.remove();
}

function addDimRow() {
  const container = document.getElementById('dimRows');
  if (!container) return;
  const div = document.createElement('div');
  div.className = 'dim-row';
  div.innerHTML = `
    <input class="form-control" type="text" name="dimension_name" placeholder="维度名称">
    <input class="form-control" type="number" name="dimension_weight" placeholder="权重%">
    <select class="form-control" name="dimension_method">
      <option value="keyword">关键词匹配</option>
      <option value="regex">正则匹配</option>
      <option value="ai">AI 语义判断</option>
    </select>
    <input class="form-control" type="text" name="dimension_keywords" placeholder="关键词(逗号分隔)">
    <input class="form-control" type="text" name="dimension_pattern" placeholder="正则(可选)">
    <button type="button" class="btn btn-sm btn-danger" onclick="removeRow(this)">×</button>`;
  container.appendChild(div);
}

function addBonusRow() {
  const container = document.getElementById('bonusRows');
  if (!container) return;
  const div = document.createElement('div');
  div.className = 'bonus-row';
  div.innerHTML = `
    <input class="form-control" type="text" name="bonus_name" placeholder="加减分项名称">
    <select class="form-control" name="bonus_type"><option value="bonus">加分</option><option value="penalty">减分</option></select>
    <input class="form-control" type="number" name="bonus_value" placeholder="分值">
    <input class="form-control" type="text" name="bonus_keywords" placeholder="命中关键词(逗号分隔)">
    <button type="button" class="btn btn-sm btn-danger" onclick="removeRow(this)">×</button>`;
  container.appendChild(div);
}
