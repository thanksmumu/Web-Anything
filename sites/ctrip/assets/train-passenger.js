'use strict';

const passengerForm = document.querySelector('#passenger-form');
const passengerFields = document.querySelector('#passenger-fields');
const addPassenger = document.querySelector('#add-passenger');
const validationBox = document.querySelector('#passenger-validation');

function setPassengerFieldsVisible(visible, focus = false) {
  if (!passengerFields || !addPassenger) return;
  passengerFields.hidden = !visible;
  addPassenger.setAttribute('aria-expanded', String(visible));
  addPassenger.textContent = visible ? '收起乘客信息' : (document.querySelector('#passenger-name')?.value ? '修改乘客' : '新增乘客');
  if (visible && focus) document.querySelector('#passenger-name')?.focus();
}

if (addPassenger && passengerFields) {
  addPassenger.addEventListener('click', () => {
    setPassengerFieldsVisible(passengerFields.hidden, passengerFields.hidden);
  });
  if (document.querySelector('#passenger-name')?.value) {
    setPassengerFieldsVisible(true, false);
  }
}

// Frequent passenger quick-select chips
document.querySelectorAll('.quick-pax-chip').forEach(chip => {
  chip.addEventListener('click', () => {
    document.querySelectorAll('.quick-pax-chip').forEach(c => c.classList.remove('active'));
    chip.classList.add('active');
    const nameEl = document.querySelector('#passenger-name');
    const docEl = document.querySelector('#passenger-document');
    const phoneEl = document.querySelector('#contact-phone');
    if (nameEl) nameEl.value = chip.dataset.name || '';
    if (docEl) docEl.value = chip.dataset.doc || '';
    if (phoneEl && chip.dataset.phone) phoneEl.value = chip.dataset.phone;
    setPassengerFieldsVisible(true, false);
    if (validationBox) validationBox.textContent = '';
  });
});

function validatePassengerForm() {
  const nameEl = document.querySelector('#passenger-name');
  const docEl = document.querySelector('#passenger-document');
  const phoneEl = document.querySelector('#contact-phone');
  const consentEl = document.querySelector('#passenger-consent');
  const name = (nameEl?.value || '').trim();
  const doc = (docEl?.value || '').trim();
  const phone = (phoneEl?.value || '').trim();
  if (name.length < 2) {
    setPassengerFieldsVisible(true, true);
    return '请输入有效的乘客姓名（至少2个字符）';
  }
  if (!/^(\d{17}[\dXx]|SIM\d{6})$/.test(doc)) {
    setPassengerFieldsVisible(true, false);
    docEl?.focus();
    return '请输入有效的18位中国大陆身份证号码';
  }
  if (!/^1\d{10}$/.test(phone)) {
    phoneEl?.focus();
    return '请输入有效的11位联系手机号码';
  }
  if (consentEl && !consentEl.checked) {
    consentEl.focus();
    return '请先勾选同意预订与退改签规则';
  }
  return '';
}

if (passengerForm) {
  passengerForm.noValidate = true;
  passengerForm.addEventListener('invalid', event => {
    event.preventDefault();
    if (event.target.closest('#passenger-fields')) setPassengerFieldsVisible(true, false);
    if (validationBox) validationBox.textContent = validatePassengerForm() || '请检查并完善必填乘客信息';
  }, true);

  passengerForm.addEventListener('submit', event => {
    const err = validatePassengerForm();
    if (err) {
      event.preventDefault();
      if (validationBox) validationBox.textContent = err;
    } else if (validationBox) {
      validationBox.textContent = '';
    }
  });
}

document.querySelectorAll('[data-passenger-info]').forEach(control => {
  control.addEventListener('keydown', event => {
    if (control.tagName === 'A' && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault();
      control.click();
    }
  });
  control.addEventListener('click', () => {
    const label = control.dataset.passengerInfo;
    const message = control.id === 'rail-auth-boundary'
      ? '请前往携程登录页验证身份或使用本人身份证件直接填写乘客信息完成购票。'
      : label === '经停信息'
        ? '经停参考：始发站准点发车 → 南京南（停2分）→ 济南西（停2分）→ 终点站正点到达。'
        : '本服务由携程旅行网提供，退改签规则与铁路12306客运规程同步执行，客服热线 95010。';
    if (typeof dialog === 'function') dialog(label, message);
  });
});
