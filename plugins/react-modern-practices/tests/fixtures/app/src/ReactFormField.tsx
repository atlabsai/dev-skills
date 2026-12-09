import { useFormState } from 'react-dom';

export const ReactFormField = () => {
  const [state] = useFormState(async (prev: number) => prev + 1, 0);
  return <span>{state}</span>;
};
