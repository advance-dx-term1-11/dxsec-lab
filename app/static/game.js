"use strict";
const el = id => document.getElementById(id);
const typing = el("typing");
let game, deadline, keys, hits, index, offset, interval;

function show(id) {
  for (const section of document.querySelectorAll("section")) {
    section.hidden = section.id !== id;
  }
}

async function post(url, data) {
  const response = await fetch(url, {
    method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data)
  });
  if (!response.ok) throw new Error(response.status);
  return response.json();
}

function draw() {
  const [title, target] = game.words[index];
  el("word").textContent = title;
  el("done").textContent = target.slice(0, offset);
  el("next").textContent = target[offset];
  el("rest").textContent = target.slice(offset + 1);
  el("hits").textContent = hits;
  el("miss").textContent = keys.length - hits;
}

el("start").onsubmit = async event => {
  event.preventDefault();
  const button = event.target.querySelector("button");
  button.disabled = true;
  el("error").textContent = "";
  try {
    game = await post("/start", {name: el("name").value});
    keys = "";
    hits = index = offset = 0;
    deadline = performance.now() + 30000;
    show("play");
    draw();
    tick();
    interval = setInterval(tick, 50);
    typing.focus();
  } catch {
    el("error").textContent = "名前と通信状況を確認して、もう一度お試しください。";
  } finally {
    button.disabled = false;
  }
};

typing.oninput = event => {
  typing.value = "";
  const key = event.data?.toLowerCase();
  if (performance.now() >= deadline || event.inputType !== "insertText" ||
      !key || !/^[a-z-]$/.test(key)) return;
  keys += key;
  const target = game.words[index][1];
  if (key === target[offset]) {
    hits++;
    if (++offset === target.length) {
      offset = 0;
      index = (index + 1) % game.words.length;
    }
  } else {
    typing.animate([{background:"#ff89aa"}, {background:"white"}], 180);
  }
  draw();
};

async function tick() {
  const remaining = Math.max(0, deadline - performance.now()) / 1000;
  el("timer").textContent = Math.ceil(remaining);
  document.querySelector("progress").value = remaining;
  if (remaining > 0) return;
  clearInterval(interval);
  typing.blur();
  try {
    const result = await post("/finish", {game: game.game, keys});
    el("player").textContent = el("name").value.trim() + " さんの結果";
    el("score").textContent = result.score + " pt";
    el("rank").textContent = '全体 ' + result.rank + ' 位（全 ' + result.total + ' プレイ）';
    el("stats").textContent = result.speed + " 打/分　正確率 " + result.accuracy + "%";
    show("result");
    el("again").focus();
  } catch {
    show("home");
    el("error").textContent = "結果を登録できませんでした。もう一度プレイしてください。";
  }
}
el("again").onclick = () => {
  show("home");
  el("name").focus();
};
