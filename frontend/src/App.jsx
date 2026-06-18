import { useEffect, useRef, useState } from "react";

function App() {
  const [input, setInput] = useState("");

  const [messages, setMessages] = useState([]);

  const ws = useRef(null);

  useEffect(() => {
    ws.current = new WebSocket(`${window.location.origin.replace("http", "ws")}/chat`);
    ws.current.onopen = () => {
      console.log("websocket connected");
    };

    ws.current.onmessage = (event) => {
      setMessages((prev) => [
        ...prev,
        {
          role: "AI",
          text: event.data,
        },
      ]);
    };

    return () => {
      ws.current.close();
      ws.current.onclose = null;
      ws.current.onerror = null;
      ws.current.onopen = null;
      ws.current.onmessage = null;
    };
  }, []);

  const sendMessage = () => {
    if (!input.trim()) return;

    setMessages((prev) => [
      ...prev,
      {
        role: "You",
        text: input,
      },
    ]);

    ws.current.send(input);

    setInput("");
  };

  return (
    <div className="w-screen h-screen bg-[#515050] flex items-center justify-center p-2">
      <div
        className="w-full max-w-[600px] h-full sm:h-[90vh] bg-[#202c33] rounded-lg shadow-lg 
        flex flex-col"
      >
        <div
          className="bg-[#202c33] text-white px-8 py-4 flex justify-center items-center 
        border-b border-gray-700"
        >
          <span className="text-lg font-semibold">Code Reviewer</span>
        </div>

        <div className="flex-1 flex flex-col gap-4 p-4 overflow-y-auto bg-[#0b141a]">
          {messages.map((msg, index) => (
            <div
              key={index}
              className={`flex ${
                msg.role === "You" ? "justify-end" : "justify-start"
              }`}
            >
              <div
                className={`px-4 py-2 rounded-2xl max-w-[85%]
                ${
                  msg.role === "You"
                    ? "bg-[#005c4b] text-white"
                    : "bg-[#202c33] text-gray-200"
                }
              `}
              >
                {msg.role === "AI" ? (
                  <pre className=" whitespace-pre-wrap break-words overflow-x-auto text-sm font-mono">
                    {msg.text}
                  </pre>
                ) : (
                  <span>{msg.text}</span>
                )}
              </div>
            </div>
          ))}
        </div>

        <div
          className="flex items-center gap-2 p-4 bg-[#202c33] border-t border-gray-700">
          <textarea
            rows="3"
            value={input}
            placeholder="Share Your Code To Review..."
            className="flex-1 resize-none bg-[#2a3942] rounded-lg px-3 py-2 text-sm text-white outline-none
              hover:ring-2 hover:ring-gray-600 transition"
            onChange={(e) => setInput(e.target.value)}
          />

          <button
            onClick={sendMessage}
            className="bg-[#007a66] text-white px-4 py-3 rounded-full hover:bg-[#019875]
              hover:ring-2 hover:ring-green-600 transition">
            ➤
          </button>
        </div>
      </div>
    </div>
  );
}

export default App;
