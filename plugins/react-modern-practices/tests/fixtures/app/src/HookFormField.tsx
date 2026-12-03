import { useFormState } from 'react-hook-form';

export const HookFormField = () => {
  const { isDirty } = useFormState();
  return <span>{String(isDirty)}</span>;
};
