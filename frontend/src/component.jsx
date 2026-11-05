import React, { useState } from 'react';
import { User, Lock, Phone, BookOpen, Calendar, ArrowRight } from 'lucide-react';

export default function ParentRegister() {
  const [formData, setFormData] = useState({
    child_name: '',
    parent_phone: '',
    class_name: 'Primary 1', // Default selection matching your image
    term_name: 'First Term', // Default term
    password: ''
  });

  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState('');

  // Pre-defined school classes matching your school standard
  const availableClasses = [
    'Pre-Nursery',
    'Nursery 1',
    'Nursery 2',
    'Primary 1',
    'Primary 2',
    'Primary 3',
    'Primary 4',
    'Primary 5',
    'Primary 6',
    'JSS 1',
    'JSS 2',
    'JSS 3',
    'SSS 1',
    'SSS 2',
    'SSS 3'
  ];

  const availableTerms = [
    'First Term',
    'Second Term',
    'Third Term'
  ];

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData((prev) => ({ ...prev, [name]: value }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setErrorMessage('');

    try {
      const response = await fetch('/parent/register', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(formData),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || 'Registration failed.');
      }

      // Handle successful registration (e.g., redirect to login or dashboard)
      alert('Account registered successfully!');
    } catch (err) {
      setErrorMessage(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 flex items-center justify-center p-4">
      <div className="max-w-md w-full bg-white p-8 rounded-2xl shadow-sm border border-gray-100">
        
        {/* Header Icon & Title */}
        <div className="flex flex-col items-center mb-6">
          <div className="w-12 h-12 bg-blue-50 text-blue-600 rounded-full flex items-center justify-center mb-3">
            <User className="w-6 h-6" />
          </div>
          <h2 className="text-2xl font-bold text-gray-900">Create Parent Account</h2>
        </div>

        {errorMessage && (
          <div className="mb-4 p-3 bg-red-50 border border-red-200 text-red-600 text-sm rounded-lg">
            {errorMessage}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          
          {/* Child's Full Name */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Child's Full Name</label>
            <input
              type="text"
              name="child_name"
              required
              value={formData.child_name}
              onChange={handleChange}
              placeholder="e.g. Example Student"
              className="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-green-500 focus:outline-none text-gray-800 text-sm"
            />
          </div>

          {/* Parent Phone Number */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Parent Phone Number</label>
            <input
              type="tel"
              name="parent_phone"
              required
              value={formData.parent_phone}
              onChange={handleChange}
              placeholder="e.g. 08012345678"
              className="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-green-500 focus:outline-none text-gray-800 text-sm"
            />
          </div>

          {/* Class Dropdown (Replaces text input) */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Class</label>
            <select
              name="class_name"
              required
              value={formData.class_name}
              onChange={handleChange}
              className="w-full px-4 py-2.5 border border-gray-300 rounded-xl bg-white focus:ring-2 focus:ring-green-500 focus:outline-none text-gray-800 text-sm"
            >
              {availableClasses.map((cls, idx) => (
                <option key={idx} value={cls}>{cls}</option>
              ))}
            </select>
          </div>

          {/* Term Dropdown (Newly Added) */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Term</label>
            <select
              name="term_name"
              required
              value={formData.term_name}
              onChange={handleChange}
              className="w-full px-4 py-2.5 border border-gray-300 rounded-xl bg-white focus:ring-2 focus:ring-green-500 focus:outline-none text-gray-800 text-sm"
            >
              {availableTerms.map((term, idx) => (
                <option key={idx} value={term}>{term}</option>
              ))}
            </select>
          </div>

          {/* Create Password */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Create Password</label>
            <input
              type="password"
              name="password"
              required
              value={formData.password}
              onChange={handleChange}
              placeholder="••••••••"
              className="w-full px-4 py-2.5 border border-gray-300 rounded-xl focus:ring-2 focus:ring-green-500 focus:outline-none text-gray-800 text-sm"
            />
          </div>

          {/* Submit Button */}
          <button
            type="submit"
            disabled={loading}
            className="w-full mt-2 bg-[#009b52] hover:bg-[#008244] text-white py-3 rounded-xl font-medium transition duration-200 flex items-center justify-center space-x-2 shadow-sm"
          >
            <span>{loading ? 'Registering...' : 'Register Account'}</span>
          </button>
        </form>

        {/* Footer Link */}
        <div className="text-center mt-6">
          <a href="/signin" className="text-sm text-blue-600 hover:underline">
            Already have an account? Sign In
          </a>
        </div>

      </div>
    </div>
  );
}