const talk = [
  { asked: ',d20', answer: 'Aqui está sua rolada: 17 🎲' },
  { asked: ',stic', answer: 'Sua foto virou figurinha.' },
  { asked: ',dl <link>', answer: 'O vídeo chega no grupo.' },
];

/** What talking to the bot looks like, typed out by the stylesheet. */
export default function Demo() {
  return (
    <div className="terminal">
      {talk.map(({ asked, answer }) => (
        <div key={asked}>
          <p className="typed">
            <b>C:\RESENHA&gt;</b>
            {asked}
          </p>
          <p>{answer}</p>
        </div>
      ))}
      <p className="typed">
        <b>C:\RESENHA&gt;</b>
        <i className="cursor" />
      </p>
    </div>
  );
}
