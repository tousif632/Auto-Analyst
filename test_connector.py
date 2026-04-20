#!/usr/bin/env python3
"""
Test script for the dynamic database connector functionality
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from database_connectors import DatabaseConnector

def test_database_connector():
    print("Testing DatabaseConnector with dynamic parameters...")

    # Test Supabase with URL
    try:
        print("\n1. Testing Supabase with URL...")
        connector = DatabaseConnector(
            'supabase',
            url='postgresql://test:test@localhost:5432/test'
        )
        print("✅ Supabase connector created successfully")
    except Exception as e:
        print(f"❌ Supabase connector failed: {e}")

    # Test MySQL with individual parameters
    try:
        print("\n2. Testing MySQL with individual parameters...")
        connector = DatabaseConnector(
            'mysql',
            host='localhost',
            port=3306,
            user='root',
            password='password',
            database='test'
        )
        print("✅ MySQL connector created successfully")
    except Exception as e:
        print(f"❌ MySQL connector failed: {e}")

    # Test MongoDB with URL
    try:
        print("\n3. Testing MongoDB with URI...")
        connector = DatabaseConnector(
            'mongodb',
            url='mongodb://localhost:27017'
        )
        print("✅ MongoDB connector created successfully")
    except Exception as e:
        print(f"❌ MongoDB connector failed: {e}")

    # Test Redis with parameters
    try:
        print("\n4. Testing Redis with parameters...")
        connector = DatabaseConnector(
            'redis',
            host='localhost',
            port=6379,
            password=''
        )
        print("✅ Redis connector created successfully")
    except Exception as e:
        print(f"❌ Redis connector failed: {e}")

    print("\n🎉 All connector tests completed!")

if __name__ == "__main__":
    test_database_connector()