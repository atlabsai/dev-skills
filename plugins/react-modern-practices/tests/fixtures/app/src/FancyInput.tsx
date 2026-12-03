import { forwardRef } from 'react';
import { Link } from 'react-router-dom';

export const FancyInput = forwardRef<HTMLInputElement>((props, ref) => <input ref={ref} {...props} />);

export const Title = (): JSX.Element => <Link to="/">home</Link>;
