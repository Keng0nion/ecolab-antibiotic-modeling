export function optionValueFor(args) {
  return (name) => {
    const prefix = `${name}=`;
    const inline = args.find((argument) => argument.startsWith(prefix));
    if (inline !== undefined) {
      const value = inline.slice(prefix.length);
      if (!value || value.startsWith("--")) throw new Error(`${name} requires a value.`);
      return value;
    }
    const index = args.indexOf(name);
    if (index === -1) return null;
    const value = args[index + 1];
    if (!value || value.startsWith("--")) throw new Error(`${name} requires a value.`);
    return value;
  };
}
