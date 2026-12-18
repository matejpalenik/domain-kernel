import reference from "@/generated/reference.json"
import site from "@/generated/site.json"

type JourneyDetails = Pick<
  (typeof reference.symbols)[number],
  "purpose" | "lifecycle" | "errors"
>

function JourneyGuidance({ purpose, lifecycle, errors }: JourneyDetails) {
  return (
    <>
      {purpose && <p>{purpose}</p>}
      {lifecycle && <p>{lifecycle}</p>}
      {errors.length > 0 && <p>Journey errors include {errors.join(", ")}.</p>}
    </>
  )
}

export function SdkReference() {
  return (
    <div>
      <p>
        {reference.symbols.length} root exports in version {site.version}.
      </p>
      <ul className="grid list-none grid-cols-1 gap-1 pl-0 sm:grid-cols-2">
        {reference.symbols.map((symbol) => (
          <li key={symbol.name}>
            <a href={`#${symbol.name}`}>{symbol.name}</a>{" "}
            <span className="text-xs">{symbol.status}</span>
          </li>
        ))}
      </ul>
      {reference.symbols.map((symbol) => (
        <section
          key={symbol.name}
          id={symbol.name}
          className="scroll-mt-24 border-t border-zinc-200 py-5 dark:border-zinc-800"
        >
          <h3 className="mt-0">{symbol.name}</h3>
          <p className="text-xs tracking-wider text-zinc-500 uppercase">
            {symbol.kind} · {symbol.status}
            {symbol.route && " · " + symbol.route}
          </p>
          <p>{symbol.description}</p>
          {symbol.status === "internal" ? (
            <p>
              Implementation detail. Applications should avoid depending on this
              export.
            </p>
          ) : (
            <>
              <code>from domain_kernel import {symbol.name}</code>
              {symbol.extras.length > 0 && (
                <p>Use with the {symbol.extras.join(", ")} extra.</p>
              )}
              <pre className="overflow-x-auto">
                <code>{symbol.signature}</code>
              </pre>
              <JourneyGuidance {...symbol} />
              {symbol.methods.map((method) => (
                <div key={method.name} className="my-4 min-w-0">
                  <h4 className="[overflow-wrap:anywhere]">{method.name}</h4>
                  <p className="text-sm">
                    {method.status} {method.route && " · " + method.route}
                  </p>
                  <pre className="overflow-x-auto">
                    <code>{method.signature.split(" / ").join("\n")}</code>
                  </pre>
                  <JourneyGuidance {...method} />
                  {method.limitation && <p>{method.limitation}</p>}
                </div>
              ))}
              {symbol.fields.length > 0 && (
                <>
                  <h4>Typed fields</h4>
                  <div
                    className="overflow-x-auto"
                    role="region"
                    aria-label={`${symbol.name} typed fields`}
                    tabIndex={0}
                  >
                    <table>
                      <thead>
                        <tr>
                          <th>Field</th>
                          <th>Type</th>
                          <th>Declared default</th>
                        </tr>
                      </thead>
                      <tbody>
                        {symbol.fields.map((field) => (
                          <tr key={field.name}>
                            <td>
                              <code>{field.name}</code>
                            </td>
                            <td>
                              <code>{field.annotation}</code>
                            </td>
                            <td>
                              <code>
                                {field.derived
                                  ? "Derived by SDK"
                                  : field.default || "—"}
                              </code>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
              {symbol.members.length > 0 && (
                <ul>
                  {symbol.members.map((member) => (
                    <li key={member.name}>
                      <code>{member.name}</code>:{" "}
                      <code className="[overflow-wrap:anywhere]">
                        {member.annotation}
                      </code>
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}
          <a
            className="text-sm"
            href={`https://github.com/matejpalenik/domain-kernel/blob/${site.revision}/${symbol.source}#L${symbol.line}`}
          >
            Read the implementation
          </a>
        </section>
      ))}
    </div>
  )
}
