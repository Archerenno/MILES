interface FormErrorProps {
  messages: readonly string[];
}

/** Errors about a whole form. Keep it mounted with no messages, so a screen reader hears them arrive. */
export function FormError({ messages }: FormErrorProps) {
  return (
    <div role="alert" className="form-error">
      {messages.length === 1 && <div>{messages[0]}</div>}
      {messages.length > 1 && (
        <ul>
          {messages.map((message, index) => (
            <li key={index}>{message}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
