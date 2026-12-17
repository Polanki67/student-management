document.addEventListener("DOMContentLoaded", () => {
    const root = document.querySelector(".school-assistant");
    if (!root) {
        return;
    }

    const panel = root.querySelector(".school-assistant-panel");
    const launcher = root.querySelector(".assistant-launcher");
    const closeButton = root.querySelector(".assistant-close");
    const form = root.querySelector(".school-chat-form");
    const input = root.querySelector("#school-chat-input");
    const sendButton = root.querySelector(".chat-send-button");
    const messageList = root.querySelector("#school-chat-messages");
    const csrfToken = form.querySelector('input[name="csrfmiddlewaretoken"]').value;

    const appendMessage = (text, role, pending = false) => {
        const row = document.createElement("div");
        const bubble = document.createElement("div");
        row.className = `chat-row ${role}-row`;
        bubble.className = `chat-bubble ${role}-bubble`;
        if (pending) {
            bubble.classList.add("pending");
        }
        bubble.textContent = text;
        row.append(bubble);
        messageList.append(row);
        messageList.scrollTop = messageList.scrollHeight;
        return bubble;
    };

    const openPanel = () => {
        panel.hidden = false;
        launcher.setAttribute("aria-expanded", "true");
        input.focus();
    };

    const closePanel = () => {
        panel.hidden = true;
        launcher.setAttribute("aria-expanded", "false");
        launcher.focus();
    };

    launcher.addEventListener("click", openPanel);
    closeButton.addEventListener("click", closePanel);

    root.querySelectorAll(".assistant-suggestions button").forEach((suggestion) => {
        suggestion.addEventListener("click", () => {
            input.value = suggestion.textContent.trim();
            form.requestSubmit();
        });
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const question = input.value.trim();
        if (!question) {
            return;
        }

        appendMessage(question, "user");
        input.value = "";
        input.disabled = true;
        sendButton.disabled = true;
        const answerBubble = appendMessage("Checking your school records…", "assistant", true);

        try {
            const response = await fetch(root.dataset.endpoint, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfToken,
                },
                body: JSON.stringify({ message: question }),
            });
            const result = await response.json();
            if (!response.ok) {
                throw new Error(result.error || "The assistant could not answer that question.");
            }
            answerBubble.textContent = result.answer;
        } catch (error) {
            console.error("School assistant request failed:", error);
            answerBubble.textContent = error.message || "I couldn't reach the assistant. Please try again.";
            answerBubble.classList.add("chat-error");
        } finally {
            answerBubble.classList.remove("pending");
            input.disabled = false;
            sendButton.disabled = false;
            input.focus();
            messageList.scrollTop = messageList.scrollHeight;
        }
    });
});
