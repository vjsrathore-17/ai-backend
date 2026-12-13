// Backend contract:
//   POST /chat
//   request:  { "message": "...", "conversation_id": "..." (omit for a new chat),
//               "images": [{ "media_type": "image/png", "data": "<base64, no prefix>" }] (optional) }
//   response: newline-delimited JSON events, plus an X-Conversation-Id header:
//     {"type": "thinking", "text": "..."}   piece of the model's reasoning summary
//     {"type": "text", "text": "..."}       piece of the reply
//     {"type": "usage", "input_tokens": 0, "output_tokens": 0}   totals; output includes thinking
//     {"type": "error", "message": "..."}   the reply failed after it had started
//   GET /conversations/{id}
//   response: { "id": "...", "messages": [{ "role": "user" | "assistant", "content": "..." }] }
const API_URL = "/chat";
const STORAGE_KEY = "conversationId";

const form = document.getElementById("chat-form");
const input = document.getElementById("input");
const sendButton = document.getElementById("send");
const newChatButton = document.getElementById("new-chat");
const messagesBox = document.getElementById("messages");
const attachButton = document.getElementById("attach");
const imageInput = document.getElementById("image-input");
const previewsBox = document.getElementById("previews");

// Limits checked here so the user gets a quick message; the backend must check them too.
const ALLOWED_IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];
const MAX_IMAGES = 5;
const MAX_IMAGE_BYTES = 5 * 1024 * 1024; // Claude accepts up to 5 MB per image

// Images chosen but not sent yet: { name, media_type, data } where data is base64.
let pendingImages = [];

// The server holds the history; the browser only remembers which conversation it is in.
let conversationId = localStorage.getItem(STORAGE_KEY);

function setConversationId(id) {
  conversationId = id;
  if (id) localStorage.setItem(STORAGE_KEY, id);
  else localStorage.removeItem(STORAGE_KEY);
}

// Reads a file and returns its bytes as a base64 string (without the "data:...;base64," prefix).
function readAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = () => reject(new Error(`Could not read ${file.name}.`));
    reader.readAsDataURL(file);
  });
}

function imageSrc(image) {
  return `data:${image.media_type};base64,${image.data}`;
}

function renderPreviews() {
  previewsBox.replaceChildren();
  previewsBox.hidden = pendingImages.length === 0;
  pendingImages.forEach((image, index) => {
    const wrapper = document.createElement("div");
    wrapper.className = "preview";
    const img = document.createElement("img");
    img.src = imageSrc(image);
    img.alt = image.name;
    const remove = document.createElement("button");
    remove.type = "button";
    remove.textContent = "×";
    remove.setAttribute("aria-label", `Remove ${image.name}`);
    remove.addEventListener("click", () => {
      pendingImages.splice(index, 1);
      renderPreviews();
    });
    wrapper.append(img, remove);
    previewsBox.appendChild(wrapper);
  });
}

async function addImages(files) {
  messagesBox.querySelectorAll(".error").forEach((el) => el.remove());
  for (const file of files) {
    if (pendingImages.length >= MAX_IMAGES) {
      addBubble("error", `You can attach up to ${MAX_IMAGES} images.`);
      break;
    }
    if (!ALLOWED_IMAGE_TYPES.includes(file.type)) {
      addBubble("error", `${file.name}: only PNG, JPEG, GIF and WebP images are supported.`);
      continue;
    }
    if (file.size > MAX_IMAGE_BYTES) {
      addBubble("error", `${file.name} is larger than 5 MB.`);
      continue;
    }
    try {
      pendingImages.push({ name: file.name, media_type: file.type, data: await readAsBase64(file) });
    } catch (error) {
      addBubble("error", error.message);
    }
  }
  renderPreviews();
}

function addBubble(type, text, images = []) {
  const bubble = document.createElement("div");
  bubble.className = `message ${type}`;
  if (images.length) {
    const strip = document.createElement("div");
    strip.className = "images";
    for (const image of images) {
      const img = document.createElement("img");
      img.src = imageSrc(image);
      img.alt = image.name;
      strip.appendChild(img);
    }
    bubble.appendChild(strip);
  }
  bubble.appendChild(document.createTextNode(text)); // a text node, so text is never run as HTML
  messagesBox.appendChild(bubble);
  messagesBox.scrollTop = messagesBox.scrollHeight;
  return bubble;
}

// Draws the thinking (collapsible), the markdown reply and the token counts in one bubble.
function renderReply(bubble, { text, thinking, usage }) {
  const previous = bubble.querySelector("details");
  bubble.replaceChildren();

  if (thinking) {
    const details = document.createElement("details");
    details.className = "thinking";
    // Open while the model is still thinking, then fold away once the reply starts
    // (unless the reader has opened it since).
    if (!text) {
      details.open = true;
    } else {
      details.dataset.folded = "1";
      details.open = previous?.dataset.folded === "1" ? previous.open : false;
    }
    const summary = document.createElement("summary");
    summary.textContent = "Thinking";
    const body = document.createElement("div");
    body.textContent = thinking;
    details.append(summary, body);
    bubble.appendChild(details);
  }

  if (text) renderMarkdown(el("div", bubble), text);

  if (usage) {
    const line = el("div", bubble);
    line.className = "usage";
    line.textContent =
      `Tokens: ${usage.input_tokens} in · ${usage.output_tokens} out (output includes thinking)`;
  }
}

function el(tag, parent) {
  const node = document.createElement(tag);
  parent.appendChild(node);
  return node;
}

async function fetchReply(message, images, onUpdate) {
  const response = await fetch(API_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      conversation_id: conversationId || undefined,
      images: images.length ? images.map(({ media_type, data }) => ({ media_type, data })) : undefined,
    }),
  });
  if (response.status === 404 && conversationId) {
    setConversationId(null);
    throw new Error("That conversation no longer exists. Send again to start a new one.");
  }
  if (!response.ok) throw new Error(`Request failed with status ${response.status}`);

  const state = { text: "", thinking: "", usage: null };
  const handleLine = (line) => {
    if (!line.trim()) return;
    const event = JSON.parse(line);
    if (event.type === "text") state.text += event.text;
    else if (event.type === "thinking") state.thinking += event.text;
    else if (event.type === "usage") state.usage = event;
    else if (event.type === "error") throw new Error(`${event.message}. Please try again.`);
    onUpdate(state);
  };

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop(); // the last piece may be an unfinished line
    lines.forEach(handleLine);
  }
  buffer += decoder.decode(); // flush any bytes still buffered
  handleLine(buffer);
  return { reply: state.text, id: response.headers.get("X-Conversation-Id") };
}

function setBusy(busy) {
  sendButton.disabled = busy;
  attachButton.disabled = busy;
  newChatButton.disabled = busy;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = input.value.trim();
  if (!text || sendButton.disabled) return;

  const images = pendingImages;
  pendingImages = [];
  renderPreviews();
  const userBubble = addBubble("user", text, images);
  messagesBox.querySelectorAll(".error").forEach((el) => el.remove());
  const replyBubble = addBubble("assistant pending", "Thinking...");
  input.value = "";
  setBusy(true);

  try {
    const { reply, id } = await fetchReply(text, images, (state) => {
      renderReply(replyBubble, state);
      replyBubble.classList.remove("pending");
      messagesBox.scrollTop = messagesBox.scrollHeight;
    });
    if (!reply.trim()) {
      throw new Error("The model returned an empty reply. Please try again.");
    }
    // The server saved this exchange; continue the same conversation next time.
    setConversationId(id);
  } catch (error) {
    // Failed turns aren't saved; the text goes back in the box to retry.
    userBubble.remove();
    replyBubble.remove();
    messagesBox.querySelectorAll(".error").forEach((el) => el.remove());
    addBubble("error", error.message);
    input.value = text;
    pendingImages = images;
    renderPreviews();
  } finally {
    setBusy(false);
    messagesBox.scrollTop = messagesBox.scrollHeight;
    input.focus();
  }
});

// Enter sends, Shift+Enter adds a new line.
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});

attachButton.addEventListener("click", () => imageInput.click());
imageInput.addEventListener("change", async () => {
  await addImages([...imageInput.files]);
  imageInput.value = ""; // lets the same file be picked again
});

newChatButton.addEventListener("click", () => {
  pendingImages = [];
  renderPreviews();
  setConversationId(null);
  messagesBox.replaceChildren();
  input.value = "";
  input.focus();
});

// After a page reload, show the conversation we were in.
async function restoreConversation() {
  if (!conversationId) return;
  setBusy(true);
  try {
    const response = await fetch(`/conversations/${encodeURIComponent(conversationId)}`);
    if (response.status === 404 || response.status === 422) {
      setConversationId(null);
      return;
    }
    if (!response.ok) throw new Error(`Request failed with status ${response.status}`);
    const { messages } = await response.json();
    for (const { role, content } of messages) {
      const bubble = addBubble(role, content);
      if (role === "assistant") renderMarkdown(bubble, content);
    }
    messagesBox.scrollTop = messagesBox.scrollHeight;
  } catch (error) {
    addBubble("error", `Could not load the earlier messages. ${error.message}`);
  } finally {
    setBusy(false);
  }
}

restoreConversation();
